"""Seed des tables clients, sessions, stagiaires et contrats.

À lancer APRÈS ``make migrate`` :
    uv run python seed.py

Le seed est idempotent : ON CONFLICT DO UPDATE sur l'id.
"""

import json
from pathlib import Path

from sqlalchemy import text

from collect._common import db_session, log
from collect.feedbacks import fetch_feedbacks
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


def seed_sessions() -> int:
    """Insérer toutes les sessions depuis mock_api.app.seed."""
    inserted = 0
    with db_session() as session:
        for s in SESSIONS_DATA:
            result = session.execute(
                text(
                    """
                    INSERT INTO sessions (
                        id, code, titre, client_id, date_debut, date_fin,
                        duree_heures, places_max
                    )
                    VALUES (
                        :id, :code, :titre, :client_id, :date_debut, :date_fin,
                        :duree_heures, :places_max
                    )
                    ON CONFLICT (id) DO UPDATE
                      SET code = EXCLUDED.code,
                          titre = EXCLUDED.titre,
                          client_id = EXCLUDED.client_id,
                          date_debut = EXCLUDED.date_debut,
                          date_fin = EXCLUDED.date_fin,
                          duree_heures = EXCLUDED.duree_heures,
                          places_max = EXCLUDED.places_max
                    """
                ),
                {
                    "id": s["id"],
                    "code": s["code"],
                    "titre": s["titre"],
                    "client_id": s["client_id"],
                    "date_debut": s["date_debut"],
                    "date_fin": s["date_fin"],
                    "duree_heures": s["duree_heures"],
                    "places_max": s["places_max"],
                },
            )
            inserted += result.rowcount or 0
    log.info("seed.sessions.done", count=inserted)
    return inserted


def seed_stagiaires() -> int:
    """Insérer tous les stagiaires depuis mock_api.app.seed."""
    inserted = 0
    with db_session() as session:
        for st in STAGIAIRES_DATA:
            result = session.execute(
                text(
                    """
                    INSERT INTO stagiaires (id, session_id, prenom, nom, email)
                    VALUES (:id, :session_id, :prenom, :nom, :email)
                    ON CONFLICT (id) DO UPDATE
                      SET session_id = EXCLUDED.session_id,
                          prenom = EXCLUDED.prenom,
                          nom = EXCLUDED.nom,
                          email = EXCLUDED.email
                    """
                ),
                {
                    "id": st["id"],
                    "session_id": st["session_id"],
                    "prenom": st["prenom"],
                    "nom": st["nom"],
                    "email": st["email"],
                },
            )
            inserted += result.rowcount or 0
    log.info("seed.stagiaires.done", count=inserted)
    return inserted


def seed_feedbacks() -> int:
    """Insérer tous les feedbacks depuis data/feedbacks/*.csv."""
    feedbacks_payload = fetch_feedbacks()
    inserted = 0
    with db_session() as transaction:
        for f in feedbacks_payload:
            result = transaction.execute(
                text(
                    """
                    INSERT INTO feedbacks (
                        id, session_id, stagiaire_email, date_saisie, note_globale, commentaire, source_csv
                    )
                    VALUES (
                        :id, :session_id, :stagiaire_email, :date_saisie, :note_globale, :commentaire, :source_csv
                    )
                    ON CONFLICT (session_id, stagiaire_email, commentaire, note_globale) DO UPDATE
                      SET date_saisie = EXCLUDED.date_saisie,
                          source_csv = EXCLUDED.source_csv
                    """
                ),
                {
                    "id": f.id,
                    "session_id": f.session_id,
                    "stagiaire_email": f.stagiaire_email,
                    "date_saisie": f.date_saisie,
                    "note_globale": f.note_globale,
                    "commentaire": f.commentaire,
                    "source_csv": f.source_csv,
                },
            )
            inserted += result.rowcount or 0
    log.info("seed.feedbacks.done", count=inserted)
    return inserted


def seed_contrats() -> int:
    """Insérer tous les contrats depuis data/contrats.json."""
    fixture = Path(__file__).parent / "data" / "contrats.json"
    if not fixture.exists():
        raise FileNotFoundError(fixture)
    contrats = json.loads(fixture.read_text(encoding="utf-8"))
    inserted = 0
    with db_session() as session:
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
                      SET client_id = EXCLUDED.client_id,
                          session_id = EXCLUDED.session_id,
                          statut = EXCLUDED.statut,
                          montant_ht = EXCLUDED.montant_ht,
                          date_signature = EXCLUDED.date_signature
                    """
                ),
                c,
            )
            inserted += result.rowcount or 0
    log.info("seed.contrats.done", count=inserted)
    return inserted


if __name__ == "__main__":
    log.info("seed.start")
    
    # 1. Insérer tous les clients (pas de dépendance)
    nb_clients = seed_clients()
    
    # 2. Insérer toutes les sessions (FK vers clients)
    nb_sessions = seed_sessions()
    
    # 3. Insérer tous les stagiaires (FK vers sessions)
    nb_stagiaires = seed_stagiaires()
    
    # 4. Insérer tous les feedbacks (FK vers sessions)
    nb_feedbacks = seed_feedbacks()
    
    # 5. Insérer tous les contrats (FK vers clients + sessions)
    nb_contrats = seed_contrats()
    
    log.info(
        "seed.done",
        clients=nb_clients,
        sessions=nb_sessions,
        stagiaires=nb_stagiaires,
        feedbacks=nb_feedbacks,
        contrats=nb_contrats,
    )
