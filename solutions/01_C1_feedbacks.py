"""Collecteur — feedbacks de fin de session (CSV).

Source : fichiers CSV dans ``data/feedbacks/*.csv``.
Cible  : table ``feedbacks``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterator

import pandas as pd
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import text

from collect._common import db_session, log


FEEDBACKS_DIR = Path(__file__).parent.parent / "data" / "feedbacks"


class FeedbackPayload(BaseModel):
    session_id: int
    stagiaire_email: str | None
    date_saisie: date
    note_globale: int = Field(ge=1, le=5)
    commentaire: str | None = None
    source_csv: str

    @field_validator("stagiaire_email", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        if v in ("", None):
            return None
        return v

    @field_validator("commentaire", mode="before")
    @classmethod
    def _strip_commentaire(cls, v):
        if v in ("", None):
            return None
        return v


def fetch_feedbacks() -> Iterator[FeedbackPayload]:
    csv_files = sorted(FEEDBACKS_DIR.glob("*.csv"))
    if not csv_files:
        log.warning("collect.feedbacks.no_csv_found", dir=str(FEEDBACKS_DIR))
        return
    for csv_path in csv_files:
        df = pd.read_csv(csv_path, sep=";", dtype=str, keep_default_na=False)
        log.info("collect.feedbacks.csv_read", file=csv_path.name, rows=len(df))
        for _, row in df.iterrows():
            try:
                yield FeedbackPayload(
                    session_id=int(row["session_id"]),
                    stagiaire_email=row["stagiaire_email"],
                    date_saisie=row["date_saisie"],
                    note_globale=int(row["note_globale"]),
                    commentaire=row["commentaire"],
                    source_csv=csv_path.name,
                )
            except (ValidationError, ValueError) as e:
                log.warning(
                    "collect.feedbacks.invalid_row",
                    file=csv_path.name,
                    row=row.to_dict(),
                    error=str(e)[:120],
                )


def upsert_feedbacks(session, feedbacks: list[FeedbackPayload]) -> tuple[int, int]:
    inserted = 0
    skipped = 0
    seen: set[tuple] = set()
    for fb in feedbacks:
        key = (fb.session_id, fb.stagiaire_email, fb.date_saisie)
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        result = session.execute(
            text(
                """
                INSERT INTO feedbacks (
                    session_id, stagiaire_email, date_saisie,
                    note_globale, commentaire, source_csv
                )
                VALUES (
                    :session_id, :stagiaire_email, :date_saisie,
                    :note_globale, :commentaire, :source_csv
                )
                ON CONFLICT (session_id, stagiaire_email, date_saisie) DO UPDATE
                  SET note_globale = EXCLUDED.note_globale,
                      commentaire = EXCLUDED.commentaire,
                      source_csv = EXCLUDED.source_csv
                """
            ),
            fb.model_dump(),
        )
        inserted += result.rowcount or 0
    return inserted, skipped


def run() -> None:
    log.info("collect.feedbacks.start")
    feedbacks = list(fetch_feedbacks())
    with db_session() as session:
        nb_inserted, nb_skipped = upsert_feedbacks(session, feedbacks)
    log.info(
        "collect.feedbacks.done",
        valid=len(feedbacks),
        upserted=nb_inserted,
        skipped_duplicates=nb_skipped,
    )


if __name__ == "__main__":
    run()
