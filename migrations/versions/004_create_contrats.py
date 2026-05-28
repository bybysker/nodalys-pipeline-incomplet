"""Crée la table contrats.

Revision ID: 004
Revises: 003
"""

from alembic import op
import sqlalchemy as sa


revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Supprimer la table s'il existe de versions antérieures cassées
    op.execute("DROP TABLE IF EXISTS contrats CASCADE")
    
    op.create_table(
        "contrats",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("client_id", sa.Integer, sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("session_id", sa.Integer, sa.ForeignKey("sessions.id"), nullable=False),
        sa.Column("statut", sa.String(255), nullable=True),
        sa.Column("montant_ht", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("date_signature", sa.DateTime, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("contrats")
