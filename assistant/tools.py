"""Outils LangChain exposés à l'assistant Nodalys.

Chaque outil ouvre sa propre connexion : c'est l'assistant qui décide
quand interroger la base.

Règle RGPD : les données nominatives sont anonymisées avant transmission
au LLM (initiales pour les noms, masquage des emails).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from langchain_core.tools import tool
from sqlalchemy import create_engine, text

QUERIES_DIR = Path(__file__).parent.parent / "queries"




def _engine_from_env(env_var: str = "DB_URL"):
    url = os.environ.get(env_var)
    if not url:
        raise RuntimeError(f"Variable d'environnement {env_var!r} non définie.")
    return create_engine(url, future=True)


def _anonymize_name(value: str) -> str:
    """'Jean Dupont' → 'J. D.'"""
    parts = str(value).split()
    return " ".join(p[0].upper() + "." for p in parts if p)


def _mask_email(value: str) -> str:
    """'jean.dupont@example.com' → 'j***@example.com'"""
    return re.sub(
        r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
        lambda m: m.group(0)[0] + "***@" + m.group(0).split("@")[1],
        str(value),
    )


# Colonnes contenant des noms → initiales
_NAME_COLS = {"prenom", "nom", "raison_sociale", "nom_complet", "titre"}
# Colonnes contenant des emails → masquage
_EMAIL_COLS = {"email", "stagiaire_email", "mail"}


def _anonymize_row(col_names: list[str], row) -> str:
    """Anonymise une ligne selon le type de colonne."""
    parts = []
    for name, value in zip(col_names, row):
        col = name.lower()
        if col in _NAME_COLS:
            parts.append(f"{name}={_anonymize_name(str(value))}")
        elif col in _EMAIL_COLS:
            parts.append(f"{name}={_mask_email(str(value))}")
        else:
            parts.append(f"{name}={value}")
    return ", ".join(parts)


@tool
def query_db(query_name: str) -> str:
    """Exécute une requête SQL prédéfinie et renvoie toutes les lignes
    avec les données nominatives anonymisées (initiales, emails masqués).

    Requêtes disponibles : contrats_actifs, feedbacks_recents,
    stagiaires_par_session, top_formations.
    """
    sql_path = QUERIES_DIR / f"{query_name}.sql"
    if not sql_path.exists():
        return "Requête inconnue : {}. Disponibles : {}".format(
            query_name,
            ", ".join(p.stem for p in QUERIES_DIR.glob("*.sql")),
        )
    sql = sql_path.read_text(encoding="utf-8")
    engine = _engine_from_env("DB_URL")
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        rows = result.fetchall()
        col_names = list(result.keys())

    if not rows:
        return "Aucun résultat."

    lines = [_anonymize_row(col_names, row) for row in rows]
    return f"{len(rows)} résultat(s) — {query_name}\n" + "\n".join(lines)


@tool
def query_feedbacks(note_min: int = 1, note_max: int = 5) -> str:
    """Renvoie tous les feedbacks dont la note est dans [note_min, note_max].

    Les emails sont masqués. Les commentaires sont tronqués à 150 caractères.
    Utile pour répondre à « quels sont les retours négatifs des dernières sessions ? ».
    """
    engine = _engine_from_env()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT f.session_id, f.stagiaire_email, f.note_globale,
                       f.commentaire, f.date_saisie, f.source_csv
                FROM feedbacks f
                WHERE f.note_globale BETWEEN :note_min AND :note_max
                ORDER BY f.note_globale ASC, f.date_saisie DESC
                """
            ),
            {"note_min": note_min, "note_max": note_max},
        ).fetchall()

    if not rows:
        return "Aucun feedback dans cette plage de notes."

    lines = [
        f"session={r[0]} email={_mask_email(r[1])} note={r[2]} date={r[4]} "
        f"| {str(r[3])[:150]}{'…' if len(str(r[3])) > 150 else ''}"
        for r in rows
    ]
    return f"{len(rows)} feedback(s) (note {note_min}–{note_max})\n" + "\n".join(lines)
