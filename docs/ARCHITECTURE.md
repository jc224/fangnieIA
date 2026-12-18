# Architecture technique — Fangnie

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
  deps.py                 # dépendances FastAPI : current_user, require_owner, require_superadmin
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
    retention.py          # effacement des messages et prospects après la durée de conservation
    leads.py              # prospects : fiches, qualification, identités Messenger
    catalog.py            # catalogue, import CSV, réglages des devis, montants autorisés
    quotes.py             # devis : numéro, lignes, PDF, demande de validation
    quote_pdf.py          # mise en page et rendu WeasyPrint
    quote_sending.py      # envoi d'un devis validé
    scoring.py            # score par règles (MVP)
    followups.py          # relances : planification et arrêt
    followup_sending.py   # relances échues : validation puis envoi
    statistics.py         # relevé quotidien et tableau des publications
    dashboard.py          # indicateurs de suivi et activité (journal event)
    pipeline.py           # changement d'étape manuel d'un prospect
    tasks.py              # tâches du gérant et rappel à l'échéance
    errors.py
  agents/
    base.py               # Tool (nom, schéma Pydantic, risque, fonction), boucle run_agent()
    orchestrator.py       # pré-filtre, classification, routage, garde-fous (cahier §7.2)
    social.py             # agent Réseaux sociaux
    sales.py              # agent Vente
    assistant.py          # chat de l'accueil : lecture et tâches seulement
    appointments.py, support.py, spec_writer.py, tracking.py   # étapes suivantes
    tools/
      social_tools.py     # proposer_calendrier, rediger_publication, programmer_publication_facebook, ...
      sales_tools.py      # chercher_produit, obtenir_prix, creer_prospect, generer_devis, ...
    prompts/
      orchestrator.md, social.md, sales.md, ...
  connectors/
    base.py               # Protocol des réseaux sociaux, compte connecté, appel HTTP commun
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
e2e/                      # pile jetable, parcours Playwright, charge Locust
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
  - `webhook_event` contient les charges utiles brutes reçues des plateformes, donc possiblement des données de clients : `fangni_app` n'y a **aucun droit**, seul `fangni_platform` y accède (`SELECT`, `INSERT`, `UPDATE`). `tenant_id` est nul à la réception et renseigné après traitement. `payload` est effacé (mis à `NULL`) après 7 jours par une tâche cron quotidienne. Pour rattacher un événement, ce rôle peut aussi lire les colonnes `tenant_id`, `platform` et `external_id` de `social_account`, jamais les jetons.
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
| `social_account` | platform (`facebook`, `tiktok` ; `instagram` en V1), external_id, name, access_token_enc bytea, refresh_token_enc bytea, token_expires_at (date à partir de laquelle il faut se reconnecter, nulle pour une page Facebook), scopes text[], unique(platform, external_id) : une page n'appartient qu'à un tenant, qui reçoit ses webhooks. Le statut `connected` / `expired` est calculé par l'API |
| `media_asset` | storage_path, mime, size_bytes, duration_s (vidéos seulement) |
| `social_post` | platform, status (`draft`, `pending_approval`, `scheduled`, `published`, `failed`, `rejected`), theme, format (`text`, `photo`, `video`), text, text_soussou, hashtags text[], call_to_action, media_idea, scheduled_at, week_of date null (semaine générée), account_id, media_id, message (texte validé, écrit par le seul exécuteur), tiktok_options jsonb (mode `direct` / `manual` et réglages validés), attempted_at (tentative unique), published_at, external_post_id, error |
| `social_interaction` | account_id (nul pour WhatsApp), kind (`comment`, `message`, `whatsapp`), external_id (unique par tenant), author_name, author_external_id, post_external_id (publication commentée), text, received_at, intent, confidence, urgency (`normal`, `high`, `critical`), status (`new`, `draft_ready`, `replied`, `hidden`, `escalated`, `ignored`), escalation_reason, reply_draft, attempted_at (tentative unique) |
| `post_metric` | post_id, captured_on (un relevé par jour), reach, views, clicks (nuls si Facebook ne les donne pas), reactions, comments, shares. `social_post.story_id` : identifiant de la publication sur la page |

### CRM et vente (module 2)

| Table | Colonnes principales |
|---|---|
| `contact` | name, source (`facebook`, `messenger`, `whatsapp`), external_id (unique par tenant ; numéro de téléphone pour WhatsApp), messenger_id null (identifiant privé d'une personne vue d'abord en commentaire). Plus tard : email, company, sector, marketing_opt_in, opted_out_at |
| `lead` | contact_id, stage (`new`, `contacted`, `qualified`, `quote_sent`, `negotiation`, `won`, `lost`), source_interaction_id null, last_activity_at, need, budget_gnf, timeline (`now`, `soon`, `later`), decision_maker. Score et température sont calculés à la lecture (`core/scoring.py`), non stockés. Plus tard : estimated_value_gnf, owner_user_id |
| `conversation` | contact_id, channel (`whatsapp`, `messenger`, `web`), current_agent, summary (résumé glissant), last_inbound_at (fenêtre 24 h), status (`open`, `human`, `closed`) |
| `message` | conversation_id, direction (`in`, `out`), author (`contact`, `agent`, `human`), text, external_id unique null, created_at |
| `follow_up` | lead_id, interaction_id (message répondu : canal et fenêtre de 24 h), step (`d1`, `d3`, `d7`), due_at, status (`planned`, `pending_approval`, `sent`, `cancelled`, `failed`), approval_id null ; une seule ouverte par prospect et par étape |
| `task` | title, due_at null, done_at null, reminded_at null (un seul rappel), created_by (`agent`, `user`) |
| `product` | name (unique par tenant), description, unit, unit_price_gnf, price_is_minimum, active ; seule source des prix |
| `quote` | lead_id null (conservé si le prospect est effacé), number (unique par tenant, ex. `D-2026-0001`), status (`pending_approval`, `sent`, `cancelled`, `failed` ; puis `accepted` après un acompte, `paid`), customer_name, total_gnf, deposit_gnf, valid_until, pdf_path |
| `quote_line` | quote_id, position, label, unit, quantity, unit_price_gnf, line_total_gnf, price_is_minimum (copie du catalogue à la date du devis) |
| `payment` | quote_id ou invoice_id (un seul des deux), provider_ref unique null (référence du lien Djomy), method null (`orange_money`, `mtn_momo`, `paycard`), amount_gnf, currency, status (`pending`, `paid`, `failed`), payment_url, expires_at, paid_at, raw jsonb (confirmation de Djomy, sans le compte du payeur) |
| `invoice` | number, period_start (une par mois), amount_gnf, currency, status (`due`, `paid`, `overdue`) — abonnement Fangnie du tenant |

### Opérations, validation et coûts

| Table | Colonnes principales |
|---|---|
| `approval_request` | agent, action_type (`publish_facebook`, `publish_tiktok`, `reply_comment`, `reply_message`, `hide_comment`, `send_private_reply`, `send_follow_up`, `send_quote`, `create_payment_link`, `send_receipt`, …), target_label, params jsonb, draft text, final text null, status (`pending`, `approved`, `rejected`, `expired`, `executed`, `failed`), expires_at (défaut +24 h), decided_by, decided_at, executed_at, error |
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
5. Cron horaire : passage en `expired` des demandes dépassées et remise en file des demandes approuvées jamais tentées.

Règles d'exécution : `executed_at` est posé avant l'appel de l'exécuteur, une action n'est donc jamais tentée deux fois. Sans exécuteur enregistré, l'action est simulée en `CONNECTORS_MODE=fake` hors production, et passe en `failed` sinon. Le lien WhatsApp est signé et expire après 24 h ; il ne remplace pas la connexion.

Les montants d'une réponse proposée par un agent sont contrôlés après coup (`agents/orchestrator.py`) : un montant absent du profil, du catalogue et des devis de la personne bloque le brouillon et transfère à un humain (`unknown_amount`). Les réglages des devis sont dans `tenant.quote_settings` (jsonb).

### 5.2 Message ou commentaire entrant

Webhook → vérification de signature → `webhook_event` via `platform_session()` (idempotence) → 200 → tâche `process_webhook_task` → `social_interaction` (`core/inbound.py`) → tâche `process_interaction_task` → orchestrateur (pré-filtre : STOP/ARRÊT, pièce jointe, spam, fenêtre de 24 h ; classification Haiku : intention + urgence + confiance ; si confiance < 0,6 → humain) → agent → brouillon de réponse → `approval_request` → exécution après validation (`core/replies.py`). Le texte reçu est une donnée non fiable : les outils du modèle ne font qu'enregistrer un résultat. Un message privé ne part que dans les 24 h suivant le dernier message de la personne. Tant qu'aucune réponse privée n'est partie vers elle, le brouillon commence par l'annonce de l'assistant IA et la façon de demander un humain (cahier §11.2).

Conservation (cahier §11.1) : cron quotidien, un `tenant_session` par tenant (`core/retention.py`). Après `CONVERSATION_RETENTION_MONTHS` (24), les `social_interaction` sont supprimées (après un STOP, la ligne reste sans texte ni nom), les textes des `approval_request` liées et les réponses proposées dans `tool_call` sont effacés ; la trace de la décision est conservée.

Webhook Meta (`/webhooks/meta`) : une ligne `webhook_event` par élément de `entry`, car une même livraison peut concerner plusieurs tenants ; la clé d'idempotence est l'empreinte de cet élément. Le worker (`process_webhook_task`) rattache l'événement au tenant propriétaire de la page puis crée les `social_interaction`.

Webhook WhatsApp : même URL et même signature. Une livraison d'objet `whatsapp_business_account` est stockée avec `source = 'whatsapp'` (une ligne par `entry`). Le worker (`_process_whatsapp`) ne retient que les changements du champ `messages` dont `metadata.phone_number_id` est `WHATSAPP_PHONE_NUMBER_ID`, et rattache l'événement au tenant dont le `slug` est `WHATSAPP_TENANT_SLUG` (V1 mono-tenant : aucune table de numéros, `social_account` ne porte que les pages Facebook et TikTok). Les textes deviennent des `social_interaction` de type `whatsapp` (clé `wamid`, `account_id` nul) puis suivent le parcours Messenger ; statuts et autres types de message sont ignorés. Sans réglage ou sans tenant : `error = 'unknown_account'`.

Prospects [RS-7] : à l'enregistrement de la décision, une intention « vente » ou « cahier_des_charges » (pas encore de module dédié) crée `contact` + `lead` (`core/leads.py`), une fois par personne. Pour un commentaire, la même transaction ajoute une demande `send_private_reply` (réponse privée Messenger : un seul message, 7 jours au plus après le commentaire). La conservation efface la fiche 24 mois après le dernier message de la personne.

Qualification [VE-1] : un message privé (Messenger ou WhatsApp) d'une personne intéressée ou d'un prospect à qualifier va à l'agent Vente (`agents/sales.py`), qui appelle une seule fois `maj_qualification` (besoin, budget, délai, décideur, réponse proposée). La fiche est mise à jour sans validation (écriture interne) ; la réponse passe par `approval_request` `reply_message`. Fiche complète : étape `qualified`. L'historique envoyé au modèle vient de `social_interaction` (10 derniers messages) ; les tables `conversation` et `message` ne sont pas encore créées. La réponse à l'invitation privée renvoie l'identifiant Messenger (`recipient_id`), enregistré sur le contact : le commentateur reste un seul prospect, et une fiche Messenger déjà créée est fusionnée. WhatsApp : connecteur simulé seulement, réception par `app.scripts.simulate_whatsapp`.

Relances [VE-3] : une réponse privée envoyée à un prospect planifie J+1, J+3, J+7 (`core/followups.py`), sauf si elle répondait à une réclamation ou une urgence, ou si la personne a récrit depuis. Cron toutes les 5 minutes : chaque relance échue devient une `approval_request` `send_follow_up` (`core/followup_sending.py`). Dans les 24 h suivant le dernier message : texte libre. Au-delà : modèle approuvé WhatsApp, non modifiable ; rien sur Messenger. Tout message de la personne annule la suite et retire la demande en attente ; l'exécuteur revérifie avant l'envoi. Le connecteur WhatsApp n'ayant qu'un fake, `send_template` ne suit encore aucun format d'API.

Statistiques [RS-8] : cron quotidien (`core/statistics.py`), connecteur `post_statistics` (insights `post_total_media_view_unique`, `post_media_view`, `post_clicks`, avec `read_insights` ; réactions, commentaires et partages par les champs de la publication). `GET /api/v1/social/statistics` calcule le top 3 et le flop 3 de la semaine.

Suivi [SV-1 à SV-3] : les indicateurs sont calculés à la lecture sur les données stockées (`core/dashboard.py`), jamais par le modèle ; rendez-vous et support ne sont pas renvoyés tant que leurs modules n'existent pas. Le chat (`POST /api/v1/chat`) n'a aucun outil sensible et refuse un montant qu'aucun outil n'a donné ; l'historique reste dans l'écran.

### 5.2 bis Connexion d'un réseau social

`POST /api/v1/social/{platform}/connect` (propriétaire) crée un `state` à usage unique (Redis, 10 min) lié au tenant et renvoie l'URL d'autorisation. Le réseau renvoie le navigateur sur `GET /api/v1/social/{platform}/callback`, qui échange le code, chiffre les jetons (`core/crypto.py`), enregistre les comptes puis redirige vers `/reseaux`. En mode fake, l'URL d'autorisation est directement ce retour. `app/core/social.py` choisit le connecteur réel ou fake. Détails des autorisations : `docs/PLATFORMS.md`.

### 5.2 ter Calendrier éditorial

Bouton ou cron du dimanche 18 h → `agents/social.py` → le modèle appelle `proposer_calendrier` → le code vérifie les 8 publications (dates, montants présents dans le profil) → brouillons `social_post`. La période couvre les 7 jours à partir du lendemain et n'est générée qu'une fois (verrou PostgreSQL par tenant).

### 5.3 Publication programmée

« Envoyer en validation » passe le `social_post` en `pending_approval` et crée l'`approval_request` `publish_facebook` dans la même transaction. L'exécuteur (`core/publication.py`) enregistre le message validé, passe en `scheduled`, puis : programmation native Facebook entre 11 min et 29 jours ; publication immédiate si l'heure est passée ; sinon le cron (toutes les 5 min) s'en charge. Le même cron confirme les publications programmées. `attempted_at` garantit une seule tentative. Échec, interruption ou absence de confirmation 15 min après l'heure → `failed` + alerte (RS-4). Refus → `rejected`, expiration → `draft`.

TikTok [RS-4, RS-5] : `POST /social/videos` (type, taille et durée vérifiés par `core/videos.py`) → brouillon → légende proposée (outil `proposer_legende`) → `publish_tiktok` (`core/tiktok_publication.py`), qui fige vidéo, légende et réglages. Les règles de partage TikTok sont contrôlées côté serveur à la soumission puis avant l'envoi, avec les réglages du créateur relus. Mode `direct` : Content Posting API (`FILE_UPLOAD` par morceaux) à l'heure prévue, puis suivi du statut par le cron ; visibilité privée seule tant que `TIKTOK_AUDITED=false`. Mode `manual` : aucun appel à TikTok, partage depuis le téléphone puis confirmation. Le jeton d'accès (2 h) est renouvelé avant usage, sous verrou de ligne.

### 5.4 Paiement Djomy

Documentation officielle : `https://developers.djomy.africa/documentation/openapi-partner.json` (v1.0, lue le 10 décembre 2026). Seuls les liens de paiement sont utilisés.

Demande `create_payment_link` (montant tiré du devis ou de la facture) → validation → `payment` `pending`, `POST /v1/links`, lien envoyé en privé (`core/payments.py`). Webhook `/webhooks/djomy` : signature `X-Webhook-Signature: v1:<HMAC-SHA256>` → `webhook_event` (clé `eventId`) → 200 → worker → `GET /v1/links/{reference}` → `paid` seulement si Djomy rapporte un paiement `SUCCESS` en GNF d'un montant suffisant → `quote.status` `accepted` ou `paid`, `event`, demande `send_receipt`. Cron toutes les 5 minutes : même vérification pour les paiements en attente, puis `failed` pour les liens expirés. Le rôle `fangni_platform` ne lit de `payment` que `id`, `tenant_id` et `provider_ref`.

Abonnement (`core/billing.py`) : le clic du gérant sur « Payer » approuve la demande de lien. Facture impayée après 7 jours : `overdue`, et appels au modèle refusés seulement si `SUBSCRIPTION_SUSPENSION=true`.

## 6. Couche LLM (`app/core/llm.py`)

- Modèles par configuration : `LLM_MODEL_DEFAULT=claude-haiku-5-5`, `LLM_MODEL_WRITER=claude-sonnet-5-5`. Prix par million de jetons dans `config` (à vérifier sur la page de tarifs Anthropic au lancement).
- `create_message()` fait un appel (avec ou sans outils) ; `complete()` en renvoie le texte.
- La boucle d'outils est dans `agents/base.py` (`run_agent`) : un outil par tâche, schéma `strict`, 8 appels au plus, arrêt dès que l'outil réussit, sinon `agent_run.status = handed_off` et événement `agent.handed_off`. Le `cache_control` du prompt système couvre aussi les outils.
- Avant chaque appel : lecture du coût du mois (`usage_cost`) ; ≥ 80 % → alerte ; ≥ 100 % → Sonnet interdit, Haiku seul ; ≥ 120 % → pas d'appel, réponse figée + transfert humain (cahier §12.4).
- Après chaque appel : écrit `llm_call`, upsert `usage_cost`. Vérifie dans les tests que `cache_read_input_tokens` > 0 au deuxième appel identique.
- Erreurs API : 2 nouvelles tentatives avec attente exponentielle, puis bascule sur le modèle de secours, puis message d'attente et remise en file (cahier §5 Résilience).
- Tâches non temps réel (résumé hebdomadaire, étiquetage) : API Batch.
- Contexte court : résumé glissant de conversation (`conversation.summary`) + 10 derniers messages au maximum.

Évaluations (`tests/evals/`, cahier §13) : le lanceur `tests.evals.run --live` reprend les prompts, les constructeurs de message et les outils des agents, et appelle l'API par `llm.send` (mêmes options, sans tenant ni journal), avec un plafond de dépense. Les outils qui lisent la base reçoivent des réponses fixes. La pile jetable de `e2e/compose.yaml` remplace Claude par `e2e/fake_llm.py` via `ANTHROPIC_BASE_URL`.

## 6 bis. Front React

- **Routage** : React Router, une route par entrée de la barre latérale de la simulation (`/`, `/reseaux`, `/vente`, `/rdv`, `/cdc`, `/support`, `/suivi`, `/vocal`, `/validations`, `/modeles`, `/abonnement`, `/admin`).
- **Données** : TanStack Query ; clés de requête par domaine ; invalidation après chaque mutation (ex. valider une demande invalide `approvals` et l'écran concerné). Rafraîchissement du badge Validations toutes les 30 s (pas de WebSocket en MVP).
- **Authentification** : cookie de session `HttpOnly`, `Secure`, `SameSite=Lax`, posé par `/api/v1/auth/verify` ; protection CSRF par en-tête `X-CSRF-Token` sur les requêtes qui modifient. Pour l'application mobile V2, l'API acceptera aussi un jeton `Bearer` (prévu, non développé en MVP).
- **Sessions** : côté serveur dans Redis (jeton aléatoire, 12 h, révocable à la déconnexion) ; le jeton CSRF est renvoyé par `/auth/verify` et `/me`. Le rôle et le statut du tenant sont relus à chaque requête.
- **PWA et 3G** : `vite-plugin-pwa` met en cache l'application et, en lecture, les listes de conversations et de tâches (cahier §5 Faible connexion) ; découpage du code par page (`React.lazy`) ; objectif page initiale < 300 Ko compressés.
- **Erreurs** : un seul composant d'erreur et le `Toast` de la simulation ; les messages viennent de l'API (`detail`).

## 6 ter. Rôles, limites de débit et adresse IP

- Toute route réservée au propriétaire (écrans Suivi, Modèles IA, Abonnement et suivants) **doit** dépendre de `deps.require_owner` ; les routes super-admin dépendent de `deps.require_superadmin`. Le filtrage du menu React ne protège rien.
- `POST /auth/request-code` : 5 demandes par heure et par numéro, 20 par heure et par adresse IP.
- L'application lit seulement `request.client.host` et jamais `X-Forwarded-For`. Uvicorn remplace cette adresse par l'en-tête uniquement si la requête vient d'un proxy de confiance (`--forwarded-allow-ips`, `127.0.0.1` par défaut).
- **À faire au déploiement** (sinon tous les clients partagent l'adresse de Caddy, donc la même limite) : 1) pare-feu : ports 80/443 ouverts aux seules plages Cloudflare ; 2) Caddy : `trusted_proxies` avec les plages Cloudflare, `client_ip_headers Cf-Connecting-Ip`, et `header_up X-Forwarded-For {client_ip}` vers `api` ; 3) uvicorn : `--proxy-headers --forwarded-allow-ips=<adresse de Caddy sur le réseau Docker>`, jamais `*` si le port 8000 est joignable autrement ; 4) vérifier avec deux connexions différentes que les adresses diffèrent.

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
META_LOGIN_CONFIG_ID=           # configuration Facebook Login for Business
META_GRAPH_VERSION=             # renseigner la version en vigueur
META_WEBHOOK_VERIFY_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_TOKEN=
WHATSAPP_TENANT_SLUG=
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
DJOMY_API_KEY=
DJOMY_SECRET=
DJOMY_BASE_URL=
SUBSCRIPTION_SUSPENSION=false
SENTRY_DSN=
TIKTOK_AUDITED=false            # true après l'audit TikTok
VIDEO_MAX_MB=100                # taille maximale d'une vidéo importée
CONVERSATION_RETENTION_MONTHS=24 # effacement des commentaires et messages
DATA_DIR=data                   # photos et vidéos, partagé par api et worker
```

## 8. Déploiement

- VPS non managé hosting.com, Ubuntu LTS, ≥ 4 Go RAM, 2 vCPU ; DNS et proxy Cloudflare (mode SSL « Full (strict) »).
- `compose.prod.yaml` : `api` (uvicorn, 2 workers), `worker` (arq, même image), `db` (pgvector/pgvector:pg16, volume), `redis` (volume, `appendonly yes`), `caddy` (TLS, gzip/brotli ; sert `frontend/dist` avec cache long sur les fichiers hachés, `index.html` sans cache, et redirige `/api` et `/webhooks` vers `api`).
- Image Caddy construite en deux temps : étape Node (`npm ci && npm run build`) puis copie de `dist/` dans l'image Caddy.
- Déploiement : GitHub Actions construit les images `api` et `caddy`, les pousse sur GHCR, puis se connecte en SSH : `docker compose pull && docker compose run --rm api alembic upgrade head && docker compose up -d`.
- Sauvegarde : cron quotidien `pg_dump` chiffré (age ou gpg) envoyé hors site ; restauration testée chaque mois (script `scripts/restore_check.sh`). RPO 24 h, RTO 4 h.
- Sécurité VPS : utilisateur non root, SSH par clé, pare-feu (22, 80, 443), mises à jour automatiques, ports Postgres/Redis non exposés.
