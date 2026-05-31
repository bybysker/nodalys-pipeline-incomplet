"""Tests d'intégration — triggers RGPD PostgreSQL.

Pré-requis : base de données accessible (make up + make migrate).
DB_URL doit être définie dans .env ou dans l'environnement.

Lancement :
    make test
    uv run pytest tests/test_rgpd_triggers.py -v

Cas couverts :
    1. INSERT feedback récent  → email ET commentaire conservés intacts
    2. INSERT feedback > J+30  → commentaire purgé, email conservé
    3. INSERT feedback > J+180 → email hashé (16 chars hex), commentaire purgé
    4. UPDATE sessions.date_fin → anonymisation en masse des feedbacks liés
"""
from __future__ import annotations

import os
import pytest
from datetime import date, timedelta

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# ---------------------------------------------------------------------------
# Fixture : connexion à la base de données
# ---------------------------------------------------------------------------

DB_URL = os.environ.get("DB_URL", "postgresql+psycopg://nodalys:nodalys@localhost:5432/nodalys")


@pytest.fixture(scope="function")
def db():
    """Connexion SQLAlchemy — une par test pour isoler les transactions."""
    engine = create_engine(DB_URL, future=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, future=True)
    session = SessionLocal()
    
    yield session
    
    # Toujours faire rollback après chaque test pour nettoyer
    try:
        session.rollback()
    except Exception:
        pass
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _insert_session(db, session_id: int, date_fin: date) -> None:
    """Insère (ou remplace) une session de test."""
    db.execute(text("""
        INSERT INTO sessions (id, code, titre, date_debut, date_fin, client_id, duree_heures, places_max)
        VALUES (:id, :code, :titre, :date_debut, :date_fin, (SELECT id FROM clients LIMIT 1), :duree_heures, :places_max)
        ON CONFLICT (id) DO UPDATE SET date_fin = EXCLUDED.date_fin
    """), {
        "id": session_id,
        "code": f"TEST-{session_id}",
        "titre": f"Session test {session_id}",
        "date_debut": date_fin - timedelta(days=30),
        "date_fin": date_fin,
        "duree_heures": 35,  # Durée standard
        "places_max": 20,    # Nombre de places
    })


def _insert_feedback(
    db,
    feedback_id: int,
    session_id: int,
    email: str,
    commentaire: str,
    date_saisie: date,
) -> None:
    """Insère un feedback de test (déclenche le trigger BEFORE INSERT)."""
    db.execute(text("""
        INSERT INTO feedbacks (id, session_id, stagiaire_email, date_saisie, note_globale, commentaire, source_csv)
        VALUES (:id, :session_id, :email, :date_saisie, 3, :commentaire, 'test')
        ON CONFLICT (id) DO UPDATE
            SET stagiaire_email = EXCLUDED.stagiaire_email,
                commentaire = EXCLUDED.commentaire,
                date_saisie = EXCLUDED.date_saisie
    """), {
        "id": feedback_id,
        "session_id": session_id,
        "email": email,
        "date_saisie": date_saisie,
        "commentaire": commentaire,
    })


def _get_feedback(db, feedback_id: int) -> dict:
    row = db.execute(
        text("SELECT stagiaire_email, commentaire FROM feedbacks WHERE id = :id"),
        {"id": feedback_id},
    ).fetchone()
    return {"email": row[0], "commentaire": row[1]}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

TODAY = date.today()
EMAIL = "jean.dupont@test.com"
COMMENT = "Très bonne formation, je recommande."


class TestTriggerInsert:
    """Trigger 1 : fn_anonymize_feedback_on_insert — BEFORE INSERT."""

    def test_feedback_recent_conserve_intact(self, db):
        """Feedback récent (< 30 jours, session < 180 jours) → rien n'est modifié."""
        session_id = 9001
        _insert_session(db, session_id, date_fin=TODAY - timedelta(days=10))
        _insert_feedback(db, 9001, session_id, EMAIL, COMMENT, date_saisie=TODAY - timedelta(days=5))
        db.flush()

        result = _get_feedback(db, 9001)
        assert result["email"] == EMAIL, "L'email ne doit pas être anonymisé"
        assert result["commentaire"] == COMMENT, "Le commentaire ne doit pas être purgé"

    def test_feedback_commentaire_purge_apres_30_jours(self, db):
        """Feedback > J+30 → commentaire purgé, email conservé."""
        session_id = 9002
        _insert_session(db, session_id, date_fin=TODAY - timedelta(days=40))
        _insert_feedback(db, 9002, session_id, EMAIL, COMMENT, date_saisie=TODAY - timedelta(days=35))
        db.flush()

        result = _get_feedback(db, 9002)
        assert result["email"] == EMAIL, "L'email ne doit pas encore être hashé (session < 180j)"
        assert result["commentaire"] is None, "Le commentaire doit être purgé après 30 jours"

    def test_feedback_email_hache_apres_180_jours(self, db):
        """Session terminée > J+180 → email hashé en SHA-256 (16 chars hex)."""
        session_id = 9003
        _insert_session(db, session_id, date_fin=TODAY - timedelta(days=200))
        _insert_feedback(db, 9003, session_id, EMAIL, COMMENT, date_saisie=TODAY - timedelta(days=195))
        db.flush()

        result = _get_feedback(db, 9003)
        assert result["email"] != EMAIL, "L'email doit être hashé"
        assert len(result["email"]) == 16, "Le hash doit faire 16 caractères"
        assert all(c in "0123456789abcdef" for c in result["email"]), \
            "Le hash doit être en hexadécimal"
        assert result["commentaire"] is None, "Le commentaire doit aussi être purgé (> 30j)"


class TestTriggerSessionUpdate:
    """Trigger 2 : fn_anonymize_feedbacks_on_session_update — AFTER UPDATE OF date_fin."""

    def test_update_date_fin_anonymise_feedbacks_en_masse(self, db):
        """Passer date_fin à > J+180 doit anonymiser tous les feedbacks de la session."""
        session_id = 9004

        # Session récente : les feedbacks ne sont pas anonymisés à l'insertion
        _insert_session(db, session_id, date_fin=TODAY - timedelta(days=10))
        _insert_feedback(db, 9010, session_id, EMAIL, COMMENT, date_saisie=TODAY - timedelta(days=5))
        _insert_feedback(db, 9011, session_id, "marie.martin@test.com", "Bonne session.", date_saisie=TODAY - timedelta(days=5))
        db.flush()

        # Vérifie que les emails sont encore lisibles
        assert _get_feedback(db, 9010)["email"] == EMAIL
        assert _get_feedback(db, 9011)["email"] == "marie.martin@test.com"

        # Passe la date_fin à > J+180 : le trigger 2 doit s'activer
        db.execute(text("""
            UPDATE sessions SET date_fin = :date_fin WHERE id = :id
        """), {"id": session_id, "date_fin": TODAY - timedelta(days=200)})
        db.flush()

        r1 = _get_feedback(db, 9010)
        r2 = _get_feedback(db, 9011)

        assert r1["email"] != EMAIL, "Email 1 doit être hashé après UPDATE sessions"
        assert len(r1["email"]) == 16, "Hash 1 doit faire 16 chars"

        assert r2["email"] != "marie.martin@test.com", "Email 2 doit être hashé"
        assert len(r2["email"]) == 16, "Hash 2 doit faire 16 chars"

    def test_update_date_fin_recente_ne_declenche_pas(self, db):
        """Passer date_fin à < J+180 ne doit PAS anonymiser les feedbacks."""
        session_id = 9005
        _insert_session(db, session_id, date_fin=TODAY - timedelta(days=10))
        _insert_feedback(db, 9020, session_id, EMAIL, COMMENT, date_saisie=TODAY - timedelta(days=5))
        db.flush()

        # Update vers une date encore récente (< 180 jours)
        db.execute(text("""
            UPDATE sessions SET date_fin = :date_fin WHERE id = :id
        """), {"id": session_id, "date_fin": TODAY - timedelta(days=50)})
        db.flush()

        result = _get_feedback(db, 9020)
        assert result["email"] == EMAIL, "L'email ne doit pas être hashé (session < 180j)"

