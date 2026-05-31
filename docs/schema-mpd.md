# Nodalys Pipeline — Modèle Physique de Données (MPD)

**Date** : 31 mai 2026  
**Version** : Migration 006 (avec triggers RGPD)  
**SGBD** : PostgreSQL 14+  

---

## 1. Vue d'ensemble — Diagramme entités-relations

```
┌──────────────┐
│   CLIENTS    │
├──────────────┤
│ PK id        │
│ UNIQ siret   │
│    code      │
│    raison    │
└──────────────┘
       ↑
       │ 1:N (FK client_id)
       │
       ├──────────────────────┬─────────────────┐
       │                      │                 │
       │                      │                 │
┌────────────────┐     ┌────────────────┐      │
│   SESSIONS     │     │   CONTRATS     │      │
├────────────────┤     ├────────────────┤      │
│ PK id          │     │ PK id          │      │
│ UNIQ code      │     │ FK client_id──→┘      │
│    titre       │     │ FK session_id──┐      │
│ FK client_id   │     │    statut      │      │
│ FK client_id───────│    montant_ht    │      │
│    date_debut  │     │    date_sign   │      │
│    date_fin    │     │    created_at  │      │
│    duree       │     │    INDEX(statut,date)│
│    places_max  │     └────────────────┘      │
│    created_at  │             ↑               │
└────────────────┘             │ 1:1           │
       ↑                        │               │
       │ 1:N                    └───────────────┘
       │ (FK session_id)
       │
┌────────────────┐
│  STAGIAIRES    │
├────────────────┤
│ PK id          │
│ FK session_id──┘
│    prenom      │
│    nom         │
│    email       │
│    created_at  │
│    INDEX(email)│
└────────────────┘


┌────────────────┐
│  FEEDBACKS     │
├────────────────┤
│ PK id          │
│ FK session_id──→ SESSIONS
│    email*      │  * Anonymisé (hash SHA-256)
│    date_saisie │    après J+180 de fin session
│    note_globale│
│    commentaire │  * NULL après J+30
│    source_csv  │
│    created_at  │
│ UNIQUE(session │
│   email,note)  │
└────────────────┘

* Triggers RGPD automatiques :
  ✓ BEFORE INSERT : anonymise email & vide commentaire si déjà expirés
  ✓ AFTER UPDATE sessions.date_fin : anonymise en masse quand J+180

```

---

## 2. Détail des tables

### Table `CLIENTS`

```sql
CREATE TABLE clients (
    id          INTEGER PRIMARY KEY,
    siret       VARCHAR(14) UNIQUE NOT NULL,
    raison_sociale VARCHAR(255) NOT NULL,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

| Colonne | Type | Contrainte | Rôle |
|---------|------|-----------|----|
| `id` | `INTEGER` | `PRIMARY KEY` | Identifiant unique |
| `siret` | `VARCHAR(14)` | `UNIQUE NOT NULL` | N° SIRET validé, clé métier |
| `raison_sociale` | `VARCHAR(255)` | `NOT NULL` | Nom commercial |
| `created_at` | `DATETIME` | Défaut: `now()` | Timestamp création |

**Indices** :
- `ix_clients_raison_sociale`(raison_sociale)

---

### Table `SESSIONS`

```sql
CREATE TABLE sessions (
    id          INTEGER PRIMARY KEY,
    code        VARCHAR(64) UNIQUE NOT NULL,
    titre       VARCHAR(255) NOT NULL,
    client_id   INTEGER NOT NULL REFERENCES clients(id),
    date_debut  DATE NOT NULL,
    date_fin    DATE NOT NULL,
    duree_heures INTEGER NOT NULL,
    places_max  INTEGER NOT NULL,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

| Colonne | Type | Contrainte | Rôle |
|---------|------|-----------|----|
| `id` | `INTEGER` | `PRIMARY KEY` | Identifiant session |
| `code` | `VARCHAR(64)` | `UNIQUE NOT NULL` | Code commercial (ex: `Q3-2026-001`) |
| `titre` | `VARCHAR(255)` | `NOT NULL` | Nom de la formation |
| `client_id` | `INTEGER` | `NOT NULL, FK` | ➜ `clients.id` |
| `date_debut` | `DATE` | `NOT NULL` | Date de démarrage |
| `date_fin` | `DATE` | `NOT NULL` | Date de clôture (trigger J+180 pour RGPD) |
| `duree_heures` | `INTEGER` | `NOT NULL` | Durée en heures (ex: 35) |
| `places_max` | `INTEGER` | `NOT NULL` | Capacité max stagiaires |
| `created_at` | `DATETIME` | Défaut: `now()` | Timestamp création |

**Indices** :
- `ix_sessions_client_id`(client_id)
- `ix_sessions_date_debut`(date_debut)

---

### Table `STAGIAIRES`

```sql
CREATE TABLE stagiaires (
    id          INTEGER PRIMARY KEY,
    session_id  INTEGER NOT NULL REFERENCES sessions(id),
    prenom      VARCHAR(128) NOT NULL,
    nom         VARCHAR(128) NOT NULL,
    email       VARCHAR(255),
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

| Colonne | Type | Contrainte | Rôle |
|---------|------|-----------|----|
| `id` | `INTEGER` | `PRIMARY KEY` | Identifiant stagiaire |
| `session_id` | `INTEGER` | `NOT NULL, FK` | ➜ `sessions.id` |
| `prenom` | `VARCHAR(128)` | `NOT NULL` | Prénom |
| `nom` | `VARCHAR(128)` | `NOT NULL` | Nom |
| `email` | `VARCHAR(255)` | `NULLABLE` | Email (RGPD: supprimé si session inactive) |
| `created_at` | `DATETIME` | Défaut: `now()` | Timestamp création |

**Indices** :
- `ix_stagiaires_session_id`(session_id)
- `ix_stagiaires_email`(email)

**Remarques RGPD** :
- Email conservé **seulement si session active** (date_fin > aujourd'hui)
- À implémenter : job suppression emails stagiaires de sessions fermées

---

### Table `FEEDBACKS`

```sql
CREATE TABLE feedbacks (
    id          INTEGER PRIMARY KEY,
    session_id  INTEGER NOT NULL REFERENCES sessions(id),
    stagiaire_email VARCHAR(255) NOT NULL,
    date_saisie DATE NOT NULL,
    note_globale INTEGER NOT NULL CHECK (note_globale BETWEEN 1 AND 5),
    commentaire TEXT,
    source_csv  VARCHAR(255) NOT NULL,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (session_id, stagiaire_email, note_globale)
);
```

| Colonne | Type | Contrainte | Rôle |
|---------|------|-----------|----|
| `id` | `INTEGER` | `PRIMARY KEY` | Identifiant feedback |
| `session_id` | `INTEGER` | `NOT NULL, FK` | ➜ `sessions.id` |
| `stagiaire_email` | `VARCHAR(255)` | `NOT NULL` | Email anonymisé après J+180 |
| `date_saisie` | `DATE` | `NOT NULL` | Date de remplissage du formulaire |
| `note_globale` | `INTEGER` | `NOT NULL, CHECK [1-5]` | Note de satisfaction (1-5) |
| `commentaire` | `TEXT` | `NULLABLE` | Texte libre (purgé après J+30) |
| `source_csv` | `VARCHAR(255)` | `NOT NULL` | Fichier source (ex: `feedbacks_2025_T2.csv`) |
| `created_at` | `DATETIME` | Défaut: `now()` | Timestamp insertion |

**Indices** :
- `ix_feedbacks_session_id`(session_id)

**Contraintes d'intégrité** :
- `UNIQUE (session_id, stagiaire_email, note_globale)` — un stagiaire = une seule note par session

**Anonymisation RGPD** (triggers automatiques) :
- **À J+30 après remplissage** : `commentaire` ➜ `NULL`
- **À J+180 après fin session** : `stagiaire_email` ➜ SHA-256 (16 chars hex)
  - Exemple: `alice@example.com` ➜ `a3f9c12b45e67d89`

---

### Table `CONTRATS`

```sql
CREATE TABLE contrats (
    id          INTEGER PRIMARY KEY,
    client_id   INTEGER NOT NULL REFERENCES clients(id),
    session_id  INTEGER NOT NULL REFERENCES sessions(id),
    statut      VARCHAR(255),
    montant_ht  NUMERIC(10,2),
    date_signature DATETIME NOT NULL,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

| Colonne | Type | Contrainte | Rôle |
|---------|------|-----------|----|
| `id` | `INTEGER` | `PRIMARY KEY` | Identifiant contrat |
| `client_id` | `INTEGER` | `NOT NULL, FK` | ➜ `clients.id` |
| `session_id` | `INTEGER` | `NOT NULL, FK` | ➜ `sessions.id` |
| `statut` | `VARCHAR(255)` | NULLABLE | État: `actif`, `solde`, `annule`, `en_attente` |
| `montant_ht` | `NUMERIC(10,2)` | NULLABLE | Prix hors taxes (ex: `2450.50`) |
| `date_signature` | `DATETIME` | `NOT NULL` | Date signature contractuelle |
| `created_at` | `DATETIME` | Défaut: `now()` | Timestamp création en base |

**Indices** :
- `ix_contrats_statut_date`(statut, date_signature) — optimise requêtes de facturation

---

## 3. Triggers RGPD

### Trigger 1 : `trg_feedbacks_anonymize_on_insert`

**Quand** : `BEFORE INSERT ON feedbacks`

**Action** : Anonymise automatiquement avant insertion si données déjà expirées

```plpgsql
CREATE FUNCTION fn_anonymize_feedback_on_insert() RETURNS TRIGGER AS $$
BEGIN
    -- Email : anonymiser si session > J+180
    IF (CURRENT_DATE - (SELECT date_fin FROM sessions WHERE id = NEW.session_id)) > 180 THEN
        NEW.stagiaire_email = SUBSTRING(encode(digest(NEW.stagiaire_email, 'sha256'), 'hex'), 1, 16);
    END IF;
    
    -- Commentaire : purger si feedback > J+30
    IF (CURRENT_DATE - NEW.date_saisie) > 30 THEN
        NEW.commentaire = NULL;
    END IF;
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

---

### Trigger 2 : `trg_sessions_anonymize_feedbacks_on_update`

**Quand** : `AFTER UPDATE OF date_fin ON sessions`

**Action** : Anonymise en masse tous les feedbacks liés quand date_fin franchit J+180

```plpgsql
CREATE FUNCTION fn_anonymize_feedbacks_on_session_update() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.date_fin IS NOT NULL AND (CURRENT_DATE - NEW.date_fin) > 180 THEN
        -- Hash tous les emails (si > 16 chars = pas encore hashés)
        UPDATE feedbacks SET stagiaire_email = SUBSTRING(
            encode(digest(stagiaire_email, 'sha256'), 'hex'), 1, 16)
        WHERE session_id = NEW.id AND LENGTH(stagiaire_email) > 16;
        
        -- Purge commentaires > 30 jours
        UPDATE feedbacks SET commentaire = NULL
        WHERE session_id = NEW.id AND commentaire IS NOT NULL 
        AND (CURRENT_DATE - date_saisie) > 30;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

---

## 4. Références et clés étrangères

| Clé | De | Vers | Cardinalité | Action suppression |
|-----|----|----|-------------|-------------------|
| `clients.id` | `sessions.client_id` | `clients.id` | 1:N | (cascade) |
| `clients.id` | `contrats.client_id` | `clients.id` | 1:N | (cascade) |
| `sessions.id` | `stagiaires.session_id` | `sessions.id` | 1:N | (cascade) |
| `sessions.id` | `feedbacks.session_id` | `sessions.id` | 1:N | (cascade) |
| `sessions.id` | `contrats.session_id` | `sessions.id` | 1:N | (cascade) |

---

## 5. Flux de données

```
Mock API (http://localhost:8001)
│
├─ GET /api/clients
│  └─ INSERT sessions.clients
│
├─ GET /api/sessions
│  └─ INSERT sessions.sessions
│
├─ GET /api/stagiaires?cursor=...  [pagination]
│  └─ INSERT sessions.stagiaires
│
└─ CSV (data/feedbacks/*.csv)
   └─ INSERT feedbacks.feedbacks
      └─ BEFORE INSERT trigger ↝ anonymise si expirée

JSON (data/contrats.json)
│
└─ INSERT contrats.contrats
   └─ Référence clients + sessions
```

---

## 6. Compliance RGPD

| Donnée | Conservation | Anonymisation | Implémentation |
|--------|--------------|---------------|----|
| `clients.siret`, `clients.raison_sociale` | 5 ans | Non | (métier client) |
| `sessions.*` | 5 ans après fin | Non | (gestion formation) |
| `stagiaires.email` | Tant que session active | Suppression | À implémenter |
| `feedbacks.email` | 6 mois après fin session | SHA-256 @ J+180 | ✅ Trigger 2 |
| `feedbacks.commentaire` | 30 jours max | NULL @ J+30 | ✅ Trigger 1+2 |
| `contrats.*` | 5 ans (délai prescription) | Non | (facturation) |

---

## 7. Indices de performance

```sql
-- Lookups rapides
ix_clients_raison_sociale          ON clients(raison_sociale)
ix_sessions_client_id              ON sessions(client_id)
ix_sessions_date_debut             ON sessions(date_debut)
ix_stagiaires_session_id           ON stagiaires(session_id)
ix_stagiaires_email                ON stagiaires(email)
ix_feedbacks_session_id            ON feedbacks(session_id)

-- Composite pour requêtes métier
ix_contrats_statut_date            ON contrats(statut, date_signature)
```

---

## 8. Extension PostgreSQL requise

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```

Nécessaire pour `digest()` + `encode()` (hashing SHA-256 des emails RGPD).


