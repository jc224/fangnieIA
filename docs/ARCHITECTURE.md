# Architecture technique — FANGNI AI

Ce document traduit le cahier des charges v0.1 (§6 à §12) en décisions de code. En cas de doute sur le **quoi**, le cahier des charges fait foi ; pour le **comment**, ce document et `CLAUDE.md` font foi.

## 1. Vue d'ensemble

Monolithe modulaire (cahier §6) : **un front React** (fichiers statiques servis par Caddy), **un processus API** (FastAPI : API JSON `/api/v1` + webhooks) et **un processus worker** (ARQ : tâches et crons). L'API et le worker partagent le même code Python, une base PostgreSQL et un Redis. Le front et l'API sont servis sur le **même domaine** (`/` → React, `/api` et `/webhooks` → FastAPI) : pas de CORS en production, cookie de session simple.

```
Navigateur (React PWA) ──HTTPS──▶ Caddy ─┬─ /        → build React (statique)
                                         └─ /api, /webhooks → api
Facebook / Messenger / TikTok / WhatsApp / Djomy
            │ webhooks (signature vérifiée, 200 en < 2 s)
            ▼
   ┌──────────────────────┐   enfile    ┌──────────────┐
   │ api (FastAPI)        │ ──────────▶ │ Redis (ARQ)  │
   │  JSON /api/v1,       │             └──────┬───────┘
   │  webhooks            │                    ▼
   └─────────┬────────────┘          ┌───────────────────┐
             │                       │ worker (ARQ)      │
             │                       │  orchestrateur,   │
             │                       │  agents, crons,   │
             │                       │  publications     │
             ▼                       └────────┬──────────┘
   ┌───────────────────────────────────────────┴─────┐
   │ PostgreSQL 16 (+ pgvector, RLS par tenant)      │
   └─────────────────────────────────────────────────┘
             Appels sortants : app/core/llm.py (API Claude), app/connectors/*
```

Fichiers (`uploads/`, PDF, vidéos) : volume Docker `/data` en MVP, derrière une petite interface `app/core/storage.py` (remplaçable par un stockage objet S3 plus tard).

## 2. Structure détaillée

```
app/
  main.py                 # create_app(): middlewares, routeurs, gestion d'erreurs
  config.py               # class Settings(BaseSettings)
  db.py                   # engine, tenant_session(tenant_id), platform_session()
  deps.py                 # dépendances FastAPI : current_user, current_tenant, db
  models/
    base.py               # Base, mixins (id uuid, tenant_id, created_at, updated_at)
    tenant.py             # Tenant, AppUser, Membership, LoginCode
    social.py             # SocialAccount, MediaAsset, SocialPost, SocialInteraction, PostMetric
    crm.py                # Contact, Lead, Conversation, Message, FollowUp, Task
    sales.py              # Product, Quote, QuoteLine, Payment, Invoice
    ops.py                # ApprovalRequest, Event, AgentRun, ToolCall, LlmCall, UsageCost, WebhookEvent
  core/
    llm.py                # LLMClient : complete(), run_tools(), coût, plafond, cache
    approvals.py          # request_approval(), approve(), reject(), execute_approved()
    events.py             # record(type, entity, payload)
    costs.py              # prix par modèle (config), budget mensuel, niveaux 80/100/120 %
    crypto.py             # encrypt()/decrypt() des jetons (Fernet, clé TOKEN_ENC_KEY)
    security.py           # OTP, sessions, vérification de signatures de webhooks
    storage.py            # save()/open()/url() des fichiers
    webhooks.py           # purge des payloads de webhook_event
    errors.py
  agents/
    base.py               # Tool (nom, schéma Pydantic, risque, fonction), boucle run_agent()
    orchestrator.py       # pré-filtre, classification, routage, garde-fous (cahier §7.2)
    social.py             # agent Réseaux sociaux
    sales.py              # agent Vente
    appointments.py, support.py, spec_writer.py, tracking.py   # étapes suivantes
    tools/
      social_tools.py     # proposer_calendrier, rediger_publication, programmer_publication_facebook, ...
      sales_tools.py      # chercher_produit, obtenir_prix, creer_prospect, generer_devis, ...
    prompts/
      orchestrator.md, social.md, sales.md, ...
  connectors/
    base.py               # Protocol commun + sélection réel/fake selon CONNECTORS_MODE
    meta.py               # Pages API (posts, commentaires, stats) + Messenger
    whatsapp.py           # WhatsApp Cloud API (notifications de validation, conversations)
    tiktok.py             # Content Posting API
    djomy.py              # création de paiement / lien, vérification de statut, webhook
    google_calendar.py    # étape Rendez-vous
    email.py              # Brevo ou SES
  schemas/                # schémas Pydantic des requêtes/réponses (source de l'OpenAPI)
  api/
    v1/                   # auth.py, social.py, leads.py, quotes.py, approvals.py, dashboard.py, admin.py ...
    webhooks/             # meta.py, tiktok.py, whatsapp.py, djomy.py
  worker.py               # WorkerSettings : functions=[...], cron_jobs=[...]
  scripts/seed.py         # tenant JeunesCodeurs + données proches de la simulation
migrations/
frontend/
  index.html
  vite.config.ts          # proxy /api → localhost:8000 en dev ; vite-plugin-pwa
  package.json            # scripts : dev, build, lint, typecheck, test, gen:api
  public/                 # manifest, icônes, polices Sora et Inter
  src/
    main.tsx, App.tsx     # routeur + QueryClientProvider
    layout/Shell.tsx      # barre latérale + zone principale (copie de la simulation), nav mobile
    components/           # Panel, Kpi, Pill, Badge, Toast, DataTable, Kanban, ChatBox, EmptyState
    pages/
      Home/               # Orchestrateur : KPI, activité des agents, chat
      Social/             # calendrier, nouvelle publication, commentaires, statistiques, comptes
      Sales/              # prospects, fiche, devis, pipeline
      Approvals/          # validations en attente + historique
      Subscription/       # offre, paiement, factures
      Admin/              # coûts par tenant (super-admin)
      Login/              # téléphone + code OTP
      ComingSoon.tsx      # Rendez-vous, CDC, Support, Suivi, Vocal, Modèles IA avant leur étape
    api/
      client.ts           # fetch typé (openapi-fetch) avec credentials: 'include'
      schema.ts           # généré par openapi-typescript, ne pas éditer
      hooks/              # useLeads(), useApprovals(), usePosts()...
    styles/app.css        # CSS extrait de docs/ui-reference/simulation.html
    i18n/fr.json
  tests/                  # vitest
e2e/                      # Playwright (parcours complets)
tests/
  conftest.py             # base de test, tenants A et B, client HTTP, fakes
  unit/  integration/  security/  evals/
docker/Dockerfile
compose.yaml              # dev : db (pgvector/pgvector:pg16), redis
compose.prod.yaml         # prod : web, worker, db, redis, caddy
Caddyfile
.env.example
```

## 3. Multi-tenant et RLS

- Trois rôles PostgreSQL : `fangni_owner` (propriétaire, utilisé **uniquement** par Alembic), `fangni_app` (utilisé par l'application, sans `BYPASSRLS`) et `fangni_platform` (avec `BYPASSRLS`, voir plus bas).
- Chaque table métier : `tenant_id uuid not null references tenant(id)`, `ALTER TABLE … ENABLE ROW LEVEL SECURITY; ALTER TABLE … FORCE ROW LEVEL SECURITY;` et la politique :
  ```sql
  CREATE POLICY tenant_isolation ON <table>
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
  ```
- `db.tenant_session(tenant_id)` ouvre une transaction et exécute `SELECT set_config('app.tenant_id', :tid, true)` (portée transaction). Les routes API l’obtiennent via `deps.current_tenant`, les tâches ARQ reçoivent toujours `tenant_id` en premier argument.
- Tables **globales sans RLS** (liste fermée) : `tenant`, `app_user`, `membership`, `login_code`, `webhook_event`.
  - `membership` a un `tenant_id` mais reste sans RLS : elle est lue à la connexion, avant le choix du tenant, quand `app.tenant_id` n'est pas encore défini. En contrepartie, ses requêtes sont filtrées strictement sur l'utilisateur authentifié (`user_id`).
  - `webhook_event` contient les charges utiles brutes reçues des plateformes, donc possiblement des données de clients : `fangni_app` n'y a **aucun droit**, seul `fangni_platform` y accède (`SELECT`, `INSERT`, `UPDATE`). `tenant_id` est nul à la réception et renseigné après traitement. `payload` est effacé (mis à `NULL`) après 7 jours par une tâche cron quotidienne.
- `db.platform_session()` (rôle `fangni_platform`) est réservée à trois usages : les routes super-admin (`api/v1/admin.py`, lecture des coûts), les webhooks (enregistrement et traitement de `webhook_event`) et la purge des payloads (`core/webhooks.py`). Aucun autre code ne l'utilise.
- Test obligatoire (`tests/security/test_tenant_isolation.py`) : pour chaque table RLS, des données du tenant A sont invisibles et non modifiables depuis une session du tenant B. Le test découvre les tables automatiquement pour qu'une nouvelle table non protégée le fasse échouer.

## 4. Schéma de base (MVP : modules 1 et 2)

Conventions : clé `id uuid default gen_random_uuid()`, `created_at timestamptz default now()`, `updated_at`; montants `bigint` en GNF + `currency char(3) default 'GNF'`; statuts en `text` avec contrainte `CHECK` (plus simple à faire évoluer que des ENUM).

### Plateforme (globales)

| Table | Colonnes principales |
|---|---|
| `tenant` | name, slug unique, plan (`discovery`, `essential`, `pro`, `business`), llm_budget_usd numeric(8,2) (défaut 5), timezone (défaut `Africa/Conakry`), business_profile jsonb (activité, ton, objectifs, horaires, sujets interdits), status (`active`, `suspended`) |
| `app_user` | name, phone unique, email, is_superadmin bool |
| `membership` | tenant_id, user_id, role (`owner`, `member`), unique(tenant_id, user_id) |
| `login_code` | user_id, code_hash, expires_at, used_at, attempts |
| `webhook_event` | source (`meta`, `tiktok`, `whatsapp`, `djomy`), idempotency_key unique, tenant_id null, payload jsonb null (purgé après 7 jours), received_at, processed_at, error |

### Réseaux sociaux (module 1)

| Table | Colonnes principales |
|---|---|
| `social_account` | platform (`facebook`, `tiktok`, `instagram`), external_id, name, access_token_enc bytea, refresh_token_enc bytea, token_expires_at, scopes text[], status (`connected`, `expired`, `error`), unique(tenant_id, platform, external_id) |
| `media_asset` | kind (`image`, `video`), storage_path, mime, size_bytes, duration_s |
| `social_post` | account_id, platform, status (`draft`, `pending_approval`, `scheduled`, `published`, `failed`, `rejected`), theme, format (`text`, `photo`, `video`), text, text_soussou, hashtags text[], call_to_action, media_id null, video_idea, scheduled_at, published_at, external_post_id, error, approval_id null, week_of date |
| `social_interaction` | account_id, platform, kind (`comment`, `message`), external_id unique, post_id null, author_name, author_external_id, text, intent, urgency (`normal`, `high`, `critical`), status (`new`, `draft_ready`, `replied`, `hidden`, `escalated`, `ignored`), reply_draft, lead_id null, received_at |
| `post_metric` | post_id, captured_at, reach, views, reactions, comments, shares, clicks |

### CRM et vente (module 2)

| Table | Colonnes principales |
|---|---|
| `contact` | name, phone, email, company, sector, source (`facebook`, `tiktok`, `messenger`, `whatsapp`, `web`, `manual`), external_ids jsonb, marketing_opt_in bool, opted_out_at |
| `lead` | contact_id, stage (`new`, `contacted`, `qualified`, `quote_sent`, `negotiation`, `won`, `lost`), need, budget_gnf, timeline, decision_maker, score int (0–100, règles en MVP), temperature (`hot`, `warm`, `cold`), estimated_value_gnf, source_interaction_id null, owner_user_id null, last_activity_at |
| `conversation` | contact_id, channel (`whatsapp`, `messenger`, `web`), current_agent, summary (résumé glissant), last_inbound_at (fenêtre 24 h), status (`open`, `human`, `closed`) |
| `message` | conversation_id, direction (`in`, `out`), author (`contact`, `agent`, `human`), text, external_id unique null, created_at |
| `follow_up` | lead_id, step (`d1`, `d3`, `d7`), due_at, status (`planned`, `pending_approval`, `sent`, `cancelled`), approval_id null |
| `task` | title, due_at, done_at, lead_id null, created_by (`agent`, `user`) |
| `product` | name, description, unit_price_gnf, active |
| `quote` | lead_id, number (unique par tenant, ex. `D-2026-0001`), status (`draft`, `pending_approval`, `sent`, `accepted`, `paid`, `expired`), total_gnf, valid_until, pdf_path, approval_id null |
| `quote_line` | quote_id, product_id null, label, quantity, unit_price_gnf, line_total_gnf |
| `payment` | quote_id null, invoice_id null, provider (`djomy`), provider_ref unique, method (`orange_money`, `mtn_momo`, `paycard`), amount_gnf, status (`pending`, `paid`, `failed`), payment_url, paid_at, raw jsonb |
| `invoice` | number, period_start, amount_gnf, status (`due`, `paid`, `overdue`) — abonnement FANGNI du tenant |

### Opérations, validation et coûts

| Table | Colonnes principales |
|---|---|
| `approval_request` | agent, action_type (`publish_facebook`, `publish_tiktok`, `reply_comment`, `reply_message`, `hide_comment`, `send_follow_up`, `send_quote`, `create_payment_link`, …), target_label, params jsonb, draft text, final text null, status (`pending`, `approved`, `rejected`, `expired`, `executed`, `failed`), expires_at (défaut +24 h), decided_by, decided_at, executed_at, error |
| `event` | id bigserial, type (`message.received`, `post.published`, `approval.decided`, `lead.created`, `payment.paid`, …), entity_type, entity_id, payload jsonb, created_at — **append-only** (pas d'UPDATE/DELETE accordé à `fangni_app`) |
| `agent_run` | agent, conversation_id null, trigger, status, tool_calls_count, started_at, ended_at, error |
| `tool_call` | agent_run_id, name, args jsonb, result jsonb, risk (`read`, `write`, `sensitive`), duration_ms, error |
| `llm_call` | agent_run_id null, purpose, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd numeric(10,6), latency_ms, request_id — **pas de contenu en clair** |
| `usage_cost` | day date, agent, model, calls, cost_usd ; unique(tenant_id, day, agent, model), mis à jour par upsert dans `llm.py` |

### Étapes suivantes (créées dans leurs étapes du plan)

`appointment` (Rendez-vous), `kb_document` / `kb_chunk` avec `embedding vector(384)` et index HNSW (Support RAG), `ticket`, `spec_document` / `spec_answer` / `spec_section` (Cahier des charges), `prediction` et `model_version` (ML, V1).

## 5. Flux clés

### 5.1 Validation humaine (cahier §4.2, §7.4)

1. Un outil sensible n'exécute rien : il appelle `approvals.request_approval(action_type, params, draft, target_label)`.
2. Le gérant voit la demande dans l'écran **Validations** (badge rouge dans la barre latérale) et reçoit une notification WhatsApp avec un lien signé (HV-2).
3. Valider / Modifier / Refuser. « Modifier » enregistre `final` (la paire `draft`/`final` sert à l'apprentissage, HV-3).
4. À l'approbation, une tâche ARQ `execute_approval(tenant_id, approval_id)` appelle l'exécuteur enregistré pour `action_type` (registre dans `approvals.py`), passe le statut à `executed` ou `failed`, écrit un `event`.
5. Cron horaire : passage en `expired` des demandes dépassées.

### 5.2 Message ou commentaire entrant

Webhook → vérification de signature → `webhook_event` via `platform_session()` (idempotence) → 200 → tâche `process_inbound` → création `social_interaction` ou `message` → orchestrateur (pré-filtre : STOP/ARRÊT, horaires, spam ; classification Haiku : intention + urgence + confiance ; si confiance < 0,6 → humain) → agent → brouillon de réponse → `approval_request` → exécution après validation.

### 5.3 Publication programmée

Validation d'un `social_post` → statut `scheduled`. Facebook : programmation native via l'API (entre 10 min et 30 jours) ou publication par cron ; TikTok : envoi via Content Posting API (en mode privé tant que l'audit n'est pas passé, sinon lien de partage manuel). Échec → statut `failed` + alerte en < 5 min (RS-4).

### 5.4 Paiement Djomy

`create_payment_link` (après validation) → `payment` `pending` → webhook Djomy → vérification de signature **et** rappel de l'API de statut → `paid` → `quote.status = paid`, `event`, reçu au client. Jamais de `paid` sans confirmation serveur.

## 6. Couche LLM (`app/core/llm.py`)

- Modèles par configuration : `LLM_MODEL_DEFAULT=claude-haiku-5-5`, `LLM_MODEL_WRITER=claude-sonnet-5-5`. Prix par million de jetons dans `config` (à vérifier sur la page de tarifs Anthropic au lancement).
- `run_tools(agent, system_prompt, tools, messages, tenant_id, max_steps=8)` : boucle d'appels d'outils, `strict` sur les schémas, `cache_control` sur le prompt système et les outils.
- Avant chaque appel : lecture du coût du mois (`usage_cost`) ; ≥ 80 % → alerte ; ≥ 100 % → Sonnet interdit, Haiku seul ; ≥ 120 % → pas d'appel, réponse figée + transfert humain (cahier §12.4).
- Après chaque appel : écrit `llm_call`, upsert `usage_cost`. Vérifie dans les tests que `cache_read_input_tokens` > 0 au deuxième appel identique.
- Erreurs API : 2 nouvelles tentatives avec attente exponentielle, puis bascule sur le modèle de secours, puis message d'attente et remise en file (cahier §5 Résilience).
- Tâches non temps réel (résumé hebdomadaire, étiquetage) : API Batch.
- Contexte court : résumé glissant de conversation (`conversation.summary`) + 10 derniers messages au maximum.

## 6 bis. Front React

- **Routage** : React Router, une route par entrée de la barre latérale de la simulation (`/`, `/reseaux`, `/vente`, `/rdv`, `/cdc`, `/support`, `/suivi`, `/vocal`, `/validations`, `/modeles`, `/abonnement`, `/admin`).
- **Données** : TanStack Query ; clés de requête par domaine ; invalidation après chaque mutation (ex. valider une demande invalide `approvals` et l'écran concerné). Rafraîchissement du badge Validations toutes les 30 s (pas de WebSocket en MVP).
- **Authentification** : cookie de session `HttpOnly`, `Secure`, `SameSite=Lax`, posé par `/api/v1/auth/verify` ; protection CSRF par en-tête `X-CSRF-Token` sur les requêtes qui modifient. Pour l'application mobile V2, l'API acceptera aussi un jeton `Bearer` (prévu, non développé en MVP).
- **Sessions** : côté serveur dans Redis (jeton aléatoire, 12 h, révocable à la déconnexion) ; le jeton CSRF est renvoyé par `/auth/verify` et `/me`. Le rôle et le statut du tenant sont relus à chaque requête.
- **PWA et 3G** : `vite-plugin-pwa` met en cache l'application et, en lecture, les listes de conversations et de tâches (cahier §5 Faible connexion) ; découpage du code par page (`React.lazy`) ; objectif page initiale < 300 Ko compressés.
- **Erreurs** : un seul composant d'erreur et le `Toast` de la simulation ; les messages viennent de l'API (`detail`).

## 7. Configuration (`.env.example`)

```
APP_ENV=dev
APP_BASE_URL=http://localhost:5173   # URL du front (liens dans les notifications)
API_BASE_URL=http://localhost:8000
SECRET_KEY=
TOKEN_ENC_KEY=
DATABASE_URL=postgresql+asyncpg://fangni_app:...@localhost:5433/fangni
DATABASE_OWNER_URL=postgresql+psycopg://fangni_owner:...@localhost:5433/fangni
DATABASE_PLATFORM_URL=postgresql+asyncpg://fangni_platform:...@localhost:5433/fangni
REDIS_URL=redis://localhost:6379/0
CONNECTORS_MODE=fake            # fake | live
ANTHROPIC_API_KEY=
LLM_MODEL_DEFAULT=claude-haiku-5-5
LLM_MODEL_WRITER=claude-sonnet-5-5
META_APP_ID=
META_APP_SECRET=
META_GRAPH_VERSION=             # renseigner la version en vigueur
META_WEBHOOK_VERIFY_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_TOKEN=
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
DJOMY_API_KEY=
DJOMY_SECRET=
DJOMY_BASE_URL=
SENTRY_DSN=
```

## 8. Déploiement

- VPS non managé hosting.com, Ubuntu LTS, ≥ 4 Go RAM, 2 vCPU ; DNS et proxy Cloudflare (mode SSL « Full (strict) »).
- `compose.prod.yaml` : `api` (uvicorn, 2 workers), `worker` (arq, même image), `db` (pgvector/pgvector:pg16, volume), `redis` (volume, `appendonly yes`), `caddy` (TLS, gzip/brotli ; sert `frontend/dist` avec cache long sur les fichiers hachés, `index.html` sans cache, et redirige `/api` et `/webhooks` vers `api`).
- Image Caddy construite en deux temps : étape Node (`npm ci && npm run build`) puis copie de `dist/` dans l'image Caddy.
- Déploiement : GitHub Actions construit les images `api` et `caddy`, les pousse sur GHCR, puis se connecte en SSH : `docker compose pull && docker compose run --rm api alembic upgrade head && docker compose up -d`.
- Sauvegarde : cron quotidien `pg_dump` chiffré (age ou gpg) envoyé hors site ; restauration testée chaque mois (script `scripts/restore_check.sh`). RPO 24 h, RTO 4 h.
- Sécurité VPS : utilisateur non root, SSH par clé, pare-feu (22, 80, 443), mises à jour automatiques, ports Postgres/Redis non exposés.
