"""Migre toutes les colonnes created_at vers TIMESTAMPTZ.

Audit RGPD : les timestamps doivent être TZ-aware pour pouvoir comparer
des évènements traversant plusieurs fuseaux (clients sur plusieurs
zones, serveurs CI, etc.). Postgres stocke ``timestamp without time
zone`` sans conversion ; on bascule sur ``timestamptz`` en supposant
l'existant en UTC.

Revision ID: 006
Revises: 005
"""

from alembic import op


revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None

TABLES = ("clients", "sessions", "stagiaires", "feedbacks", "contrats")


def upgrade() -> None:
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {table} "
            f"ALTER COLUMN created_at TYPE timestamptz USING created_at AT TIME ZONE 'UTC'"
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {table} "
            f"ALTER COLUMN created_at TYPE timestamp USING created_at AT TIME ZONE 'UTC'"
        )
