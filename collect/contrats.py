"""Collecteur — contrats de formation Nodalys.

Source : fichier JSON ``data/contrats.json``.
Cible  : table ``contrats`` (Postgres).

Chaque contrat est lié à un client et à une session.
L'upsert est idempotent (clé naturelle : ``id``).

Lancement :
    uv run python -m collect.contrats
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import text

from collect._common import (
    db_session,
    log,
)
from collect.sessions import SessionPayload

# ---------------------------------------------------------------------------
# Schéma de validation
# ---------------------------------------------------------------------------

STATUTS_VALIDES = {"actif", "solde", "annule", "en_attente"}


class ContratPayload(BaseModel):
    """Schéma d'un contrat tel que stocké dans data/contrats.json."""

    id: int
    client_id: int
    session_id: int
    statut: str = Field(pattern=r"^(actif|solde|annule|en_attente)$")
    montant_ht: Decimal = Field(ge=Decimal("0"))
    date_signature: date


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


def fetch_contrats() -> list[ContratPayload]:
    """Lit ``data/contrats.json`` et valide chaque enregistrement via pydantic."""
    fixture = Path(__file__).parent.parent / "data" / "contrats.json"

    if not fixture.exists():
        raise FileNotFoundError(
            f"Fichier de données introuvable : {fixture}. "
            "Lance 'uv run python scripts/generate_contrats_fixture.py' pour le générer."
        )

    raw: list[dict] = json.loads(fixture.read_text(encoding="utf-8"))
    items = [ContratPayload.model_validate(item) for item in raw]
    log.info("collect.contrats.fetched", count=len(items))
    return items


# ---------------------------------------------------------------------------
# Persistance
# ---------------------------------------------------------------------------


def upsert_contrats(session, contrats: list[ContratPayload]) -> int:
    """Upsert idempotent — clé naturelle : ``id``."""
    inserted = 0
    for c in contrats:
        result = session.execute(
            text(
                """
                INSERT INTO contrats (
                    id, client_id, session_id, statut, montant_ht, date_signature
                )
                VALUES (
                    :id, :client_id, :session_id, :statut, :montant_ht, :date_signature
                )
                ON CONFLICT (id) DO UPDATE
                  SET client_id       = EXCLUDED.client_id,
                      session_id      = EXCLUDED.session_id,
                      statut          = EXCLUDED.statut,
                      montant_ht      = EXCLUDED.montant_ht,
                      date_signature  = EXCLUDED.date_signature
                """
            ),
            c.model_dump(),
        )
        inserted += result.rowcount or 0
    return inserted


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------


def run() -> None:
    log.info("collect.contrats.start")
    contrats = fetch_contrats()
    with db_session() as session:
        nb_contrats = upsert_contrats(session, contrats)
    log.info("collect.contrats.done", count=nb_contrats)


if __name__ == "__main__":
    run()

