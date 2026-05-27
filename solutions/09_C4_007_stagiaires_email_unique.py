"""Contrainte unicité sur (session_id, email) dans stagiaires.

Règle métier : un·e même stagiaire ne peut s'inscrire qu'une fois à une
session donnée. L'email est la clé naturelle d'identification (cf.
mémo RGPD), couplée à la session.

Revision ID: 007
Revises: 006
"""

from alembic import op


revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Déduplique d'abord en gardant l'id le plus bas par (session_id, email)
    # non-null.
    op.execute(
        """
        DELETE FROM stagiaires s1
        USING stagiaires s2
        WHERE s1.email IS NOT NULL
          AND s1.session_id = s2.session_id
          AND s1.email = s2.email
          AND s1.id > s2.id
        """
    )
    op.create_unique_constraint(
        "uq_stagiaires_session_email", "stagiaires", ["session_id", "email"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_stagiaires_session_email", "stagiaires", type_="unique")
