"""Seed des tables clients, sessions, stagiaires et contrats.

À lancer APRÈS ``make migrate`` :
    uv run python seed.py

Le seed est idempotent : ON CONFLICT DO UPDATE sur l'id.
"""

from sqlalchemy import text

from collect._common import db_session, log
from mock_api.app.seed import CLIENTS_DATA, SESSIONS_DATA, STAGIAIRES_DATA


def seed_clients() -> int:
    """Insérer tous les clients depuis mock_api.app.seed."""
    inserted = 0
    with db_session() as session:
        for client in CLIENTS_DATA:
            result = session.execute(
                text(
                    """
                    INSERT INTO clients (id, siret, raison_sociale)
                    VALUES (:id, :siret, :raison_sociale)
                    ON CONFLICT (id) DO UPDATE
                      SET raison_sociale = EXCLUDED.raison_sociale
                    """
                ),
                {
                    "id": client["id"],
                    "siret": client["siret"],
                    "raison_sociale": client["raison_sociale"],
                },
            )
            inserted += result.rowcount or 0
    log.info("seed.clients.done", count=inserted)
    return inserted


if __name__ == "__main__":
    log.info("seed.start")
    
    # Insérer tous les clients (pas de dépendance)
    nb_clients = seed_clients()
    
    log.info(
        "seed.done",
        clients=nb_clients
    )
