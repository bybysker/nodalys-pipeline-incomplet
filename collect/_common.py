"""Outillage commun à tous les collecteurs Nodalys."""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Iterator

import httpx
import structlog
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ]
)

log = structlog.get_logger()


def get_db_url() -> str:
    url = os.environ.get("DB_URL")
    if not url:
        raise RuntimeError(
            "DB_URL n'est pas définie. Copie .env.example en .env et renseigne-la."
        )
    return url


def get_api_base_url() -> str:
    return os.environ.get("NODALYS_API_BASE_URL", "http://localhost:8001")


def make_engine() -> Engine:
    return create_engine(get_db_url(), future=True)


@contextmanager
def db_session() -> Iterator[Session]:
    engine = make_engine()
    SessionLocal = sessionmaker(bind=engine, autoflush=False, future=True)
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


MAX_RETRIES = 6
MAX_BACKOFF = 30.0


def http_get_json(url: str, **kwargs) -> dict:
    """GET + retry qui respecte ``Retry-After`` quand le serveur le renvoie.

    Pour les autres erreurs HTTP, backoff exponentiel borné à
    ``MAX_BACKOFF``.
    """
    backoff = 1.0
    for attempt in range(1, MAX_RETRIES + 1):
        with httpx.Client(timeout=10.0) as client:
            response = client.get(url, **kwargs)
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            wait = float(retry_after) if retry_after else backoff
            log.warning(
                "http.rate_limited",
                url=url,
                attempt=attempt,
                wait_s=wait,
            )
            time.sleep(min(wait, MAX_BACKOFF))
            backoff = min(backoff * 2, MAX_BACKOFF)
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"http_get_json: {MAX_RETRIES} tentatives échouées pour {url}")
