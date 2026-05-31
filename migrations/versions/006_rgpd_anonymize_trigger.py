"""Ajout des triggers RGPD pour anonymisation automatique.

Revision ID: 006
Revises: 005
Create Date: 2026-05-31 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crée deux triggers PostgreSQL pour l'anonymisation RGPD."""

    # pgcrypto fournit digest() / encode() nécessaires pour le hash SHA-256
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    # ---------------------------------------------------------------------------
    # Trigger 1 : BEFORE INSERT on feedbacks
    # Anonymise un feedback lors de son insertion s'il doit l'être
    # ---------------------------------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION fn_anonymize_feedback_on_insert()
        RETURNS TRIGGER AS $$
        DECLARE
            v_session_date_fin DATE;
            v_days_since_session_end INTEGER;
            v_days_since_feedback_date INTEGER;
        BEGIN
            -- Récupère la date_fin de la session
            SELECT date_fin INTO v_session_date_fin
            FROM sessions
            WHERE id = NEW.session_id;

            -- Calcule les jours écoulés (DATE - DATE = INTEGER en PostgreSQL)
            v_days_since_session_end = (CURRENT_DATE - v_session_date_fin);
            v_days_since_feedback_date = (CURRENT_DATE - NEW.date_saisie);

            -- Si la session est terminée depuis > 180 jours : hashe l'email
            IF v_days_since_session_end > 180 THEN
                NEW.stagiaire_email = SUBSTRING(
                    encode(digest(NEW.stagiaire_email, 'sha256'), 'hex'),
                    1,
                    16
                );
            END IF;

            -- Si le feedback date de > 30 jours : vide le commentaire
            IF v_days_since_feedback_date > 30 THEN
                NEW.commentaire = NULL;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER trg_feedbacks_anonymize_on_insert
        BEFORE INSERT ON feedbacks
        FOR EACH ROW
        EXECUTE FUNCTION fn_anonymize_feedback_on_insert();
    """)

    # ---------------------------------------------------------------------------
    # Trigger 2 : AFTER UPDATE OF date_fin on sessions
    # Anonymise en masse les feedbacks dès que la session franchit J+180
    # ---------------------------------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION fn_anonymize_feedbacks_on_session_update()
        RETURNS TRIGGER AS $$
        BEGIN
            -- Si date_fin vient de franchir le seuil J+180
            IF NEW.date_fin IS NOT NULL
               AND (CURRENT_DATE - NEW.date_fin) > 180
            THEN
                -- Anonymise les emails (hash SHA-256 de 16 chars)
                UPDATE feedbacks
                SET stagiaire_email = SUBSTRING(
                    encode(digest(stagiaire_email, 'sha256'), 'hex'),
                    1,
                    16
                )
                WHERE session_id = NEW.id
                  AND LENGTH(stagiaire_email) > 16;  -- Évite de re-hasher un email déjà hashé

                -- Purge aussi les commentaires qui ont > 30 jours (= date_saisie < J-30)
                UPDATE feedbacks
                SET commentaire = NULL
                WHERE session_id = NEW.id
                  AND commentaire IS NOT NULL
                  AND (CURRENT_DATE - date_saisie) > 30;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER trg_sessions_anonymize_feedbacks_on_update
        AFTER UPDATE OF date_fin ON sessions
        FOR EACH ROW
        EXECUTE FUNCTION fn_anonymize_feedbacks_on_session_update();
    """)


def downgrade() -> None:
    """Supprime les triggers RGPD."""
    op.execute("DROP TRIGGER IF EXISTS trg_feedbacks_anonymize_on_insert ON feedbacks;")
    op.execute("DROP TRIGGER IF EXISTS trg_sessions_anonymize_feedbacks_on_update ON sessions;")
    op.execute("DROP FUNCTION IF EXISTS fn_anonymize_feedback_on_insert();")
    op.execute("DROP FUNCTION IF EXISTS fn_anonymize_feedbacks_on_session_update();")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto;")


