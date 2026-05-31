# Audit du pipeline Nodalys — 28 mai 2026

> Analyse complète du flux de données : ce qui fonctionne (**OK**), ce qui manque (**MISSING**) et ce qui est cassé (**KO**).

---

## Schéma de données

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          SOURCES DE DONNÉES                             │
│                                                                         │
│   ┌─────────────────────┐        ┌──────────────────────────────────┐   │
│   │    Mock API (FastAPI)│        │   Fichiers CSV                   │   │
│   │    localhost:8001    │        │   data/feedbacks/*.csv           │   │
│   │                     │        │   (2024 T3 → 2025 T3)            │   │
│   │  GET /api/sessions  │        └──────────────┬───────────────────┘   │
│   │  GET /api/stagiaires│                       │ 🔴 KO — non branché   │
│   └──────────┬──────────┘        ┌──────────────────────────────────┐   │
│              │                   │   data/contrats.json             │   │
│              │                   │   (fixtures)                     │   │
│              │                   └──────────────┬───────────────────┘   │
└──────────────┼───────────────────────────────────┼─────────────────────┘
               │                                   │
               ▼                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           COLLECTE / SEED                               │
│                                                                         │
│   collect/sessions.py          collect/feedbacks.py     seed.py        │
│   ┌─────────────────────┐      ┌────────────────────┐  ┌─────────────┐ │
│   │ fetch_sessions()  ✅│      │ run()           🔴 │  │seed_contrats│ │
│   │ upsert_clients()  ✅│      │ NotImplementedError│  │()        🔴 │ │
│   │ upsert_sessions() ✅│      │ CSV jamais lu      │  │table absente│ │
│   │ upsert_stagiaires │      └────────────────────┘  └─────────────┘ │
│   │ ()            🟠  │                                               │
│   │ (1ère page seult) │                                               │
│   └─────────────────────┘                                             │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        BASE DE DONNÉES PostgreSQL 16                    │
│                                                                         │
│  ┌──────────────┐     ┌────────────────────────┐                        │
│  │   clients  ✅│◄────│   sessions           ✅ │                        │
│  │──────────────│     │────────────────────────│                        │
│  │ id (PK)      │     │ id (PK)                │                        │
│  │ siret        │     │ code                   │                        │
│  │ raison_social│     │ titre                  │                        │
│  │ created_at   │     │ client_id (FK)         │                        │
│  └──────────────┘     │ date_debut / date_fin  │                        │
│                       │ duree_heures           │                        │
│                       │ places_max             │                        │
│                       └───────────┬────────────┘                        │
│                                   │                                     │
│              ┌────────────────────┴──────────────────┐                  │
│              │                                       │                  │
│              ▼                                       ▼                  │
│  ┌────────────────────────┐      ┌────────────────────────────────┐     │
│  │   stagiaires        ✅ │      │   feedbacks                 ✅ │     │
│  │────────────────────────│      │────────────────────────────────│     │
│  │ id (PK)                │      │ id (PK)                        │     │
│  │ session_id (FK)        │      │ session_id (FK)                │     │
│  │ prenom / nom           │      │ stagiaire_email                │     │
│  │ email                  │      │ date_saisie                    │     │
│  │ created_at             │      │ note_globale (1-5)             │     │
│  └────────────────────────┘      │ commentaire                    │     │
│                                  │ source_csv                     │     │
│                                  │ created_at                     │     │
│                                  └────────────────────────────────┘     │
│                                                                         │
│  ┌────────────────────────────────────────────────────────────────┐     │
│  │   contrats                                          🔴 MISSING │     │
│  │────────────────────────────────────────────────────────────────│     │
│  │  Migration 004 absente — table jamais créée                    │     │
│  │  id, client_id, session_id, statut, montant_ht, date_signature │     │
│  └────────────────────────────────────────────────────────────────┘     │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         REQUÊTES SQL (queries/)                         │
│                                                                         │
│  top_formations.sql          ✅  sessions Q3  par nb stagiaires         │
│  stagiaires_par_session.sql  🟠  GROUP BY incomplet (raison_sociale)    │
│  feedbacks_recents.sql       🟠  syntaxe invalide : INTERVAL manquant   │
│  contrats_actifs.sql         🔴  JOIN sur table contrats inexistante    │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         ASSISTANT LangChain                             │
│                                                                         │
│  assistant/tools.py                                                     │
│  ┌───────────────────────────┐   ┌──────────────────────────────────┐   │
│  │ query_db(query_name)   ✅ │   │ query_feedbacks(note_min/max) 🔴 │   │
│  │ Charge le .sql depuis     │   │ Utilise DB_FEEDBACK_URL          │   │
│  │ queries/, exécute en BDD  │   │ (var inexistante, doit être      │   │
│  └───────────────────────────┘   │  DB_URL) + commenté dans agent   │   │
│                                  └──────────────────────────────────┘   │
│                                                                         │
│  assistant/agent.py                                                     │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │ build_agent()                                                 🔴 │   │
│  │ Importe create_agent() → n'existe pas dans LangChain 1.x        │   │
│  │ Doit être create_react_agent() ou create_tool_calling_agent()    │   │
│  │ query_feedbacks commenté des tools (TODO non résolu)             │   │
│  └──────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│              LLM — Kimi-K2.6 (Azure AI Foundry)                         │
│              AZURE_AI_INFERENCE_ENDPOINT / API_KEY / MODEL              │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Tableau de bord par étape

### 1 — Infrastructure (`docker-compose.yml`)

| Composant | Statut | Détail |
|---|:---:|---|
| PostgreSQL 16 (volumes + healthcheck) | ✅ OK | Prêt à l'emploi |
| Mock API FastAPI (port 8001) | ✅ OK | Build, healthcheck, rate-limit 429 |

---

### 2 — Schéma BDD (migrations Alembic)

| Fichier | Statut | Détail |
|---|:---:|---|
| `001_create_sessions_and_clients.py` | ✅ OK | Tables + index |
| `002_create_stagiaires.py` | ✅ OK | FK sessions, index email |
| `003_create_feedbacks.py` | ✅ OK | Contrainte unique session/email/date |
| **`004_create_contrats.py`** | 🔴 MISSING | **Fichier absent** — `make migrate` échoue dès 005 |
| `005_add_contrats_index.py` | 🔴 KO | `down_revision = "004"` → bloqué |

---

### 3 — Mock API (`mock_api/app/`)

| Endpoint / Feature | Statut | Détail |
|---|:---:|---|
| `GET /health` | ✅ OK | |
| `GET /api/sessions` | ✅ OK | Toutes les sessions en une fois |
| `GET /api/stagiaires?cursor=` | ✅ OK | Pagination cursor OK (PAGE_SIZE=25) |
| Rate limiting (429 + Retry-After) | ✅ OK | Fenêtre 1 s, cooldown 5 s |
| Champ `telephone_personnel` dans seed | ⚠️ RGPD | Exposé dans la réponse API — ne doit pas être collecté |

---

### 4 — Collecte (`collect/`)

| Fonction | Statut | Détail |
|---|:---:|---|
| `_common.http_get_json` (retry tenacity) | ✅ OK | 3 essais, backoff exponentiel |
| `_common.db_session` (commit/rollback) | ✅ OK | |
| `sessions.fetch_sessions()` | ✅ OK | Appel API + validation Pydantic |
| `sessions.upsert_clients()` | ✅ OK | Upsert idempotent ON CONFLICT |
| `sessions.upsert_sessions()` | ✅ OK | Upsert idempotent ON CONFLICT |
| `sessions.upsert_stagiaires()` | 🟠 KO | Pagination non gérée — seule la 1re page est récupérée |
| `feedbacks.run()` | 🔴 KO | `NotImplementedError` — CSV jamais lus ni insérés |

---

### 5 — Seed fixtures

| Élément | Statut | Détail |
|---|:---:|---|
| `data/contrats.json` | ✅ OK | Fichier présent et valide |
| `seed.py → seed_contrats()` | 🔴 KO | INSERT dans `contrats` → table inexistante |

---

### 6 — Requêtes SQL (`queries/`)

| Fichier | Statut | Détail |
|---|:---:|---|
| `top_formations.sql` | ✅ OK | Requête de référence, fonctionnelle |
| `stagiaires_par_session.sql` | 🟠 KO | `cl.raison_sociale` dans SELECT mais absent du GROUP BY |
| `feedbacks_recents.sql` | 🟠 KO | `'7 days'` → doit être `INTERVAL '7 days'` |
| `contrats_actifs.sql` | 🔴 KO | JOIN sur table `contrats` inexistante |

---

### 7 — Assistant LangChain (`assistant/`)

| Élément | Statut | Détail |
|---|:---:|---|
| `tools.query_db` | ✅ OK | Charge le `.sql`, exécute, renvoie les lignes |
| `tools.query_feedbacks` | 🔴 KO | Utilise `DB_FEEDBACK_URL` (var inexistante) au lieu de `DB_URL` |
| `agent.build_agent()` | 🔴 KO | `create_agent()` n'existe pas dans LangChain 1.x |
| `agent` — `query_feedbacks` dans tools | 🔴 KO | Commenté depuis le refactor, jamais rebranché |
| `scripts/chat.py` | 🔴 KO | Dépend de `build_agent()` → cassé en cascade |

---

### 8 — Tests (`tests/`)

| Élément | Statut | Détail |
|---|:---:|---|
| `test_smoke.py` | ✅ OK | Vérifient la présence de `pyproject.toml` et `alembic.ini` |
| Tests collecteurs (sessions, feedbacks) | 🔴 MISSING | Aucun test métier |
| Tests seed / migrations | 🔴 MISSING | |
| Tests requêtes SQL | 🔴 MISSING | |
| Tests agent / tools | 🔴 MISSING | |

---

## Récapitulatif des blocages par priorité

### 🔴 Bloquants — pipeline ne démarre pas

| # | Fichier à créer / corriger | Impact |
|---|---|---|
| 1 | Créer `migrations/versions/004_create_contrats.py` | Débloque `make migrate`, `make seed`, `contrats_actifs.sql` |
| 2 | Implémenter `collect/feedbacks.py` (lecture CSV → upsert) | Débloque `make ingest` complet |
| 3 | Corriger `agent.py` : `create_agent` → `create_react_agent` | Débloque `make chat` |

### 🟠 Dégradants — données partielles ou requêtes en erreur

| # | Fichier | Correctif |
|---|---|---|
| 4 | `collect/sessions.py::upsert_stagiaires` | Boucler sur `next_cursor` jusqu'à `None` |
| 5 | `assistant/tools.py::query_feedbacks` | Remplacer `DB_FEEDBACK_URL` par `DB_URL` |
| 6 | `agent.py::build_agent` | Dé-commenter `tools.append(query_feedbacks)` |
| 7 | `queries/stagiaires_par_session.sql` | Ajouter `cl.raison_sociale` au GROUP BY |
| 8 | `queries/feedbacks_recents.sql` | `'7 days'` → `INTERVAL '7 days'` |

### ⚠️ Conformité RGPD

| # | Fichier | Action |
|---|---|---|
| 9 | `mock_api/app/seed.py` | Supprimer `telephone_personnel` de la réponse API |

