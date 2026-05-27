"""Tests positifs — branche instructor uniquement.

Vérifie que chacun des 12 fixes est en place. À ne PAS porter sur main.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest


REPO_ROOT = Path(__file__).parent.parent


def test_004_migration_present():
    assert (
        REPO_ROOT / "migrations" / "versions" / "004_add_contrats_table.py"
    ).exists()


def test_006_tz_migration_present():
    assert (
        REPO_ROOT / "migrations" / "versions" / "006_tz_aware_timestamps.py"
    ).exists()


def test_007_unique_email_migration_present():
    assert (
        REPO_ROOT / "migrations" / "versions" / "007_stagiaires_email_unique.py"
    ).exists()


def test_feedbacks_collector_implemented():
    from collect.feedbacks import fetch_feedbacks
    rows = list(fetch_feedbacks())
    assert len(rows) > 100
    assert all(1 <= r.note_globale <= 5 for r in rows)


def test_contrats_actifs_sql_fixed():
    sql = (REPO_ROOT / "queries" / "contrats_actifs.sql").read_text(encoding="utf-8")
    assert "JOIN clients" in sql
    assert "c.stagiaire_id" not in sql


def test_stagiaires_par_session_sql_fixed():
    sql = (REPO_ROOT / "queries" / "stagiaires_par_session.sql").read_text(encoding="utf-8")
    # raison_sociale doit être dans le GROUP BY ou dans une fonction d'agrégation
    assert "GROUP BY s.titre, cl.raison_sociale" in sql


def test_feedbacks_recents_sql_fixed():
    sql = (REPO_ROOT / "queries" / "feedbacks_recents.sql").read_text(encoding="utf-8")
    assert "INTERVAL '7 days'" in sql


def test_common_honors_retry_after():
    src = (REPO_ROOT / "collect" / "_common.py").read_text(encoding="utf-8")
    assert "Retry-After" in src
    assert "response.status_code == 429" in src


def test_sessions_paginates_stagiaires():
    src = (REPO_ROOT / "collect" / "sessions.py").read_text(encoding="utf-8")
    assert "next_cursor" in src
    assert "fetch_all_stagiaires" in src or "while" in src


def test_tools_query_db_has_docstring_and_formats():
    src = (REPO_ROOT / "assistant" / "tools.py").read_text(encoding="utf-8")
    assert "_mapping" in src  # formatage row → dict
    assert "DB_FEEDBACK_URL" not in src


def test_agent_binds_query_feedbacks():
    src = (REPO_ROOT / "assistant" / "agent.py").read_text(encoding="utf-8")
    assert "# tools.append(query_feedbacks)" not in src
    assert "query_feedbacks" in src


@pytest.fixture
def mock_llm(monkeypatch):
    fake = MagicMock()
    fake.invoke.return_value = MagicMock(content="Réponse canned.")
    monkeypatch.setattr(
        "assistant.agent.AzureAIChatCompletionsModel",
        lambda *a, **kw: fake,
    )
    monkeypatch.setenv("AZURE_AI_INFERENCE_ENDPOINT", "http://fake")
    monkeypatch.setenv("AZURE_AI_INFERENCE_API_KEY", "fake")
    return fake


def test_build_agent_succeeds_with_mocked_llm(mock_llm):
    from assistant.agent import build_agent
    agent = build_agent()
    assert agent is not None
