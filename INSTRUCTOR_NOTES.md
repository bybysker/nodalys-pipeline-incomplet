# Notes formateur — nodalys-pipeline-incomplet (Brief 1)

Branche `instructor` : pipeline restauré, **12 bugs** corrigés. Cette
branche est **locale uniquement** — ne jamais pousser sur GitHub. Le
repo public ne contient que `main` (état héritage à corriger).

---

## Vue d'ensemble — 12 trous, 4 compétences

| # | C-code | Fichier | Symptôme | Ordre conseillé |
|---|--------|---------|----------|-----------------|
| 1 | C1 | `collect/feedbacks.py` | `NotImplementedError("pas branché")` | 5 |
| 2 | C1 | `collect/sessions.py` | Stagiaires en base : 25/352 | 3 |
| 3 | C1 | `collect/_common.py` | `RetryError` après page 11 | 4 |
| 4 | C2 | `queries/contrats_actifs.sql` | `column c.stagiaire_id does not exist` | 7 |
| 5 | C2 | `queries/stagiaires_par_session.sql` | `column "cl.raison_sociale" must appear in the GROUP BY` | 6 |
| 6 | C2 | `queries/feedbacks_recents.sql` | `invalid input syntax for type interval: "7 days"` | 8 |
| 7 | C4 | `migrations/versions/004_*` | `alembic upgrade head` → `KeyError: '004'` | 1 |
| 8 | C4 | `migrations/versions/001-003` | `created_at` est `TIMESTAMP` au lieu de `TIMESTAMPTZ` | 9 |
| 9 | C4 | `migrations/versions/002` | `stagiaires.email` : pas de contrainte d'unicité | 2 |
| 10 | C10 | `assistant/tools.py:query_db` | `ValueError: Function must have a docstring` à l'import | 10 |
| 11 | C10 | `assistant/tools.py:query_db` | Outil renvoie `str(rows)` brut — l'LLM ne sait pas lire | 11 |
| 12 | C10 | `assistant/agent.py` + `assistant/tools.py:query_feedbacks` | `query_feedbacks` non bindé + `DB_FEEDBACK_URL` (typo) | 12 |

L'ordre conseillé permet à chaque correctif de débloquer le suivant. Le
trou 7 (migration manquante) doit être résolu en premier : sans lui,
rien ne tourne.

---

## Détail par trou

### 1. C1 — `collect/feedbacks.py` (CSV non branché)

**Symptôme.** `make ingest` → `NotImplementedError: collect.feedbacks.run() : pas branché.`

**Cause.** Stub laissé par le/la prédécesseur·e en attendant l'API exports v2.

**Fix attendu.** Reproduire la structure de `collect/sessions.py` :
schéma pydantic (`FeedbackPayload`), `fetch_feedbacks()` qui lit les
CSV un par un (séparateur `;`, encodage UTF-8), `upsert_feedbacks()`
avec `ON CONFLICT (session_id, stagiaire_email, date_saisie) DO UPDATE`,
`run()` orchestrateur + entrée `__main__`. Logging structlog cohérent.

Lignes invalides (note=99, email vide) → loggées en warning, batch
continue. Voir `solutions/01_C1_feedbacks.py`.

### 2. C1 — Pagination /api/stagiaires

**Symptôme.** Après ingestion : `SELECT COUNT(*) FROM stagiaires` donne
25 alors que `/health` annonce 352.

**Cause.** Le mock_api expose `/api/stagiaires` paginé (cursor). Le
collecteur ne lit que la première page :

```python
payload = http_get_json(f"{base}/api/stagiaires")
```

**Fix.** Boucle sur `next_cursor` :

```python
cursor = None
while True:
    url = f"{base}/api/stagiaires"
    if cursor: url = f"{url}?cursor={cursor}"
    payload = http_get_json(url)
    ...
    cursor = payload.get("next_cursor")
    if not cursor: break
```

Cf. `solutions/02_C1_stagiaires_pagination.py`.

### 3. C1 — Retry-After non honoré

**Symptôme.** Une fois la pagination en place, le collecteur fait 14
requêtes en <0.5s et déclenche le rate-limit du mock_api :

```
RetryError: ... HTTPStatusError ... 429 Too Many Requests
```

**Cause.** `_common.py` utilise tenacity avec `wait_exponential(min=1, max=8)` —
ignore le header `Retry-After: 5` renvoyé par le serveur. tenacity
abandonne après 3 tentatives en moins de 5s, donc avant la fin du
cooldown.

**Fix.** Boucle manuelle qui parse `Retry-After`, ou wait-strategy
custom dans tenacity. Voir `solutions/03_C1_retry_after.py`.

### 4. C2 — `queries/contrats_actifs.sql` (mauvais JOIN)

**Symptôme.** PostgreSQL :

```
ERROR: column c.stagiaire_id does not exist
```

**Cause.** La requête joint `contrats` à `stagiaires` sur une colonne
`contrats.stagiaire_id` qui n'existe pas. Le schéma réel relie
`contrats` à `clients` (le client paye la session).

**Fix.** Réécrire la jointure via `clients` + grouper par
`raison_sociale`. Voir `solutions/04_C2_contrats_actifs.sql`.

### 5. C2 — `queries/stagiaires_par_session.sql` (GROUP BY)

**Symptôme.**

```
ERROR: column "cl.raison_sociale" must appear in the GROUP BY clause
or be used in an aggregate function
```

**Cause.** `cl.raison_sociale` est sélectionnée mais absente du `GROUP BY`,
et il n'y a pas de dépendance fonctionnelle (la clé primaire `cl.id`
n'est pas non plus dans le `GROUP BY`).

**Fix.** Ajouter `cl.raison_sociale` au `GROUP BY`. Voir
`solutions/05_C2_stagiaires_par_session.sql`.

### 6. C2 — `queries/feedbacks_recents.sql` (INTERVAL)

**Symptôme.**

```
ERROR: invalid input syntax for type interval: "7 days"
```

**Cause.** PostgreSQL veut `INTERVAL '7 days'`, pas `'7 days'` :
`NOW() - '7 days'` est interprété comme `timestamptz - text` → bourde.

**Fix.** `WHERE f.created_at > NOW() - INTERVAL '7 days'`. Voir
`solutions/06_C2_feedbacks_recents.sql`.

### 7. C4 — Migration 004 manquante

**Symptôme.** `make migrate` → `KeyError: '004'`.

**Cause.** La migration `005_add_contrats_index.py` a `down_revision = "004"`,
mais le fichier `004_*.py` n'existe pas.

**Fix.** Créer `004_add_contrats_table.py` selon les conventions des
migrations 001-003 : table `contrats(id, client_id FK, session_id FK,
statut, montant_ht, date_signature, created_at)`, indexes
`ix_contrats_client_id` et `ix_contrats_session_id`. Voir
`solutions/07_C4_004_add_contrats_table.py`.

### 8. C4 — TIMESTAMP au lieu de TIMESTAMPTZ

**Symptôme.** Latent — observable via `\d stagiaires` : `created_at` est
`timestamp without time zone`. Audit RGPD défavorable : pas de notion
de fuseau pour les traces.

**Cause.** `sa.DateTime` par défaut sans `timezone=True`.

**Fix.** Migration supplémentaire qui passe toutes les colonnes
`created_at` en `timestamptz` (en supposant l'existant en UTC). Voir
`solutions/08_C4_006_tz_aware_timestamps.py`.

### 9. C4 — `stagiaires.email` sans UNIQUE

**Symptôme.** `SELECT email, COUNT(*) FROM stagiaires GROUP BY email
HAVING COUNT(*) > 1` retourne des lignes — doublons.

**Cause.** Pas de contrainte sur l'email ; la règle métier (un·e
stagiaire = une inscription par session) n'est pas appliquée.

**Fix.** Migration qui ajoute `UNIQUE(session_id, email)` après
déduplication. Modifier aussi l'upsert dans `collect/sessions.py` pour
respecter cette contrainte (dedupe avant insert). Voir
`solutions/09_C4_007_stagiaires_email_unique.py`.

### 10. C10 — `query_db` sans docstring

**Symptôme.** `import assistant.tools` lève :

```
ValueError: Function must have a docstring if description not provided.
```

(côté `langchain_core.tools.structured.from_function`).

**Cause.** Le décorateur `@tool` extrait la description depuis le
docstring ; sans lui, refus.

**Fix.** Ajouter un docstring expliquant ce que fait l'outil et le
format de son paramètre `query_name`. Voir
`solutions/10_C10_query_db_docstring.py`.

### 11. C10 — `query_db` renvoie des rows bruts

**Symptôme.** L'agent reçoit en contexte une chaîne de la forme
`[('MARKETING-2025T3', 'Marketing digital — 2025 T3', datetime.date(2025, 7, 13), 0), ...]` —
tuples sans noms de colonnes, dates en repr Python. Il répond approximativement
ou abandonne.

**Cause.** `return str(rows)` où `rows = result.fetchall()`.

**Fix.** Mapper chaque row en dict via `r._mapping`, puis formater en
texte tabulaire lisible. Voir `solutions/11_C10_query_db_format.py`.

### 12. C10 — `query_feedbacks` débranché + typo env

**Symptôme combo.** L'outil `query_feedbacks` :
- (a) n'est pas bindé à l'agent : `tools = [query_db]` puis ligne
  `# tools.append(query_feedbacks)` commentée
- (b) si on l'appelle directement, lève
  `RuntimeError: Variable d'environnement 'DB_FEEDBACK_URL' non définie.`

**Cause.** Refactor à moitié fait. La variable `.env` s'appelle `DB_URL`,
pas `DB_FEEDBACK_URL`.

**Fix.** Décommenter le bind ET remplacer `DB_FEEDBACK_URL` →
`DB_URL`. Voir `solutions/12_C10_query_feedbacks_fix.diff`.

---

## Démo de fin de brief

Une fois les 12 fixes en place :

```bash
make up                    # postgres + mock_api healthy
make migrate               # 7 migrations passent
make seed                  # 60 contrats chargés
make ingest                # 45 sessions, 344 stagiaires (8 dedupes), 421 feedbacks
make chat                  # agent répond avec les bonnes requêtes
```

Les questions canard pour la démo :
1. « Top 3 des sessions Q3 par effectif » → `query_db('top_formations')`
2. « Combien de contrats actifs chez Bordeaux Métropole ? » → `query_db('contrats_actifs')`
3. « Effectif réel des sessions Dev IA » → `query_db('stagiaires_par_session')`
4. « Feedbacks avec note ≤ 2 cette dernière semaine » → `query_db('feedbacks_recents')` + `query_feedbacks(1, 2)`

---

## Solutions livrées

- `solutions/01_C1_feedbacks.py`
- `solutions/02_C1_stagiaires_pagination.py`
- `solutions/03_C1_retry_after.py`
- `solutions/04_C2_contrats_actifs.sql`
- `solutions/05_C2_stagiaires_par_session.sql`
- `solutions/06_C2_feedbacks_recents.sql`
- `solutions/07_C4_004_add_contrats_table.py`
- `solutions/08_C4_006_tz_aware_timestamps.py`
- `solutions/09_C4_007_stagiaires_email_unique.py`
- `solutions/10_C10_query_db_docstring.py` (diff)
- `solutions/11_C10_query_db_format.py` (diff)
- `solutions/12_C10_query_feedbacks_fix.diff`

À ne PAS partager avec les apprenant·es avant la fin du brief.
