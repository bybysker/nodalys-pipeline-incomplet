"""Collecteur — feedbacks de fin de session (CSV).

Source : fichiers CSV dans ``data/feedbacks/*.csv``.
Cible  : table ``feedbacks``.

WIP — laissé en plan en attendant le passage à l'API exports v2.
À reprendre.
"""

from __future__ import annotations

import csv
import os
from datetime import date
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import text

from collect._common import (
    db_session,
    log,
)


class FeedbackPayload(BaseModel):
    """Schéma d'un feedback."""

    id: int
    session_id: int
    stagiaire_email: str
    date_saisie: date
    note_globale: int = Field(ge=1, le=5)
    commentaire: Optional[str] = None  # Nullable après purge RGPD (J+30)
    source_csv: str


def fetch_feedbacks(extension: str = "*.csv") -> list[FeedbackPayload]:
    """Lit les fichiers de l'extension spécifiée du répertoire FEEDBACKS_DIR et valide la charge utile via pydantic."""
    feedbacks_dir = Path(__file__).parent.parent / "data" / "feedbacks"
    
    log.info(f"fetch.feedbacks.scanning", path=str(feedbacks_dir), pattern=extension)
    
    if not feedbacks_dir.exists():
        log.warning(f"Répertoire {feedbacks_dir} introuvable — aucun feedback chargé")
        return []
    
    items: list[FeedbackPayload] = []
    csv_files = sorted(feedbacks_dir.glob(extension))
    
    if not csv_files:
        log.warning(f"Aucun fichier {extension} trouvé dans {feedbacks_dir}")
        return []
    
    log.info(f"fetch.feedbacks.found_files", count=len(csv_files))
    
    for csv_file in csv_files:
        log.info(f"fetch.feedbacks.parsing", filename=csv_file.name)
        file_count = 0
        with open(csv_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row_idx, row in enumerate(reader, start=2):  # start=2 car ligne 1 = header
                # Skip si email ou commentaire manquants
                stagiaire_email = row.get("stagiaire_email", "").strip()
                commentaire = row.get("commentaire", "").strip()
                if not stagiaire_email or not commentaire:
                    log.warning(f"fetch.feedbacks.skip_incomplete", file=csv_file.name, row=row_idx, 
                                reason="missing email" if not stagiaire_email else "missing comment")
                    continue
                
                try:
                    feedback = FeedbackPayload(
                        id=len(items) + 1,
                        session_id=int(row["session_id"]),
                        stagiaire_email=stagiaire_email,
                        date_saisie=date.fromisoformat(row["date_saisie"]),
                        note_globale=int(row["note_globale"]),
                        commentaire=commentaire,
                        source_csv=csv_file.name,
                    )
                    items.append(feedback)
                    file_count += 1
                except Exception as e:
                    log.warning(f"fetch.feedbacks.parse_error", file=csv_file.name, row=row_idx, error=str(e))
        
        log.info(f"fetch.feedbacks.file_done", filename=csv_file.name, count=file_count)
    
    log.info(f"fetch.feedbacks.total_loaded", count=len(items))
    return items


def upsert_feedback(db_engine, feedback_payloads: list[FeedbackPayload]) -> int:
    """Upsert idempotent des feedbacks."""
    inserted = 0
    for feedback_payload in feedback_payloads:
        result = db_engine.execute(
            text(
                """
                INSERT INTO feedbacks (
                    id, session_id, stagiaire_email, date_saisie, note_globale, commentaire, source_csv
                )
                VALUES (
                    :id, :session_id, :stagiaire_email, :date_saisie, :note_globale, :commentaire, :source_csv
                )
                ON CONFLICT (session_id, stagiaire_email, note_globale) DO UPDATE
                  SET date_saisie = EXCLUDED.date_saisie,
                      commentaire = EXCLUDED.commentaire,
                      source_csv = EXCLUDED.source_csv
                """
            ),
            feedback_payload.model_dump(),
        )
        inserted += result.rowcount or 0
    return inserted


def run() -> None:
    log.info("collect.feedbacks.start")
    feedbacks_payload = fetch_feedbacks()
    with db_session() as feedback_dbset:
        nb_feedbacks = upsert_feedback(feedback_dbset, feedbacks_payload)
    log.info(
        "collect.feedbacks.done",
        count=nb_feedbacks
    )


if __name__ == "__main__":
    run()
