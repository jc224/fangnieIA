# FANGNI AI

SaaS multi-tenant pour les PME de Guinee : une equipe d'agents IA coordonnes par un orchestrateur, avec validation humaine de toute action sensible. Backend FastAPI (Python 3.12), front React dans `frontend/`.

## Commandes

```bash
uv sync
docker compose up -d db redis
uv run alembic upgrade head
uv run python -m app.scripts.seed
uv run uvicorn app.main:app --reload
uv run arq app.worker.WorkerSettings
uv run pytest -q
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

## Etape 0.1 : squelette backend et infra

- `pyproject.toml` : dependances (fastapi, uvicorn, pydantic-settings) et outils de dev (pytest, ruff, mypy).
- `app/main.py` : `create_app()` monte le routeur `/api/v1`.
- `app/config.py` : `Settings` lu depuis l'environnement (`.env.example` fourni, `CONNECTORS_MODE=fake`).
- `app/api/v1/health.py` : `GET /api/v1/health` renvoie `{"status": "ok"}`.
- `tests/unit/test_health.py` : test du endpoint de sante.
- `compose.yaml` : PostgreSQL 16 + pgvector et Redis, avec volumes et healthchecks.
- `docker/Dockerfile` : image Python 3.12 avec uv.
- `.github/workflows/ci.yml` : CI backend (ruff, mypy, pytest) et frontend (lint, typecheck, test, build).

## Etape 0.2 : base, migrations et RLS

- `docker/initdb/01_roles.sql` : roles `fangni_owner` (migrations), `fangni_app` (application, soumis a la RLS) et `fangni_platform` (super-admin, webhooks et purge, `BYPASSRLS`), plus la base `fangni_test`. Script idempotent, execute automatiquement sur un volume neuf.
- `app/db.py` : `tenant_session(tenant_id)` et `platform_session()`.
- `app/models/` : tables globales (`tenant`, `app_user`, `membership`, `login_code`, `webhook_event`) et tables isolees par tenant (`approval_request`, `event`, `agent_run`, `tool_call`, `llm_call`, `usage_cost`).
- `migrations/` : migration `0001` avec politiques RLS et privileges. `event` est en ajout seul pour l'application.
- `tests/security/` : acces croise entre deux tenants ; toute nouvelle table non globale sans politique RLS fait echouer le test.
- `tests/integration/` : les modeles correspondent aux migrations et la purge des payloads fonctionne.
- `membership` reste sans RLS car elle est lue a la connexion, avant le choix du tenant ; ses requetes sont filtrees strictement par utilisateur (`docs/ARCHITECTURE.md` §3).
- Migration `0002` : `webhook_event` est retiree a `fangni_app` et reservee a `fangni_platform` ; `payload` devient nullable.
- `app/core/webhooks.py` et `app/worker.py` : effacement des payloads de plus de 7 jours, chaque jour a 3 h (UTC).

PostgreSQL est expose sur le port 5433 pour ne pas entrer en conflit avec une installation locale. Copier `.env.example` vers `.env` avant d'utiliser Alembic.

Si le volume de base existait avant cette etape, creer les roles une fois :

```bash
docker compose up -d db
docker compose exec db psql -U postgres -d fangni -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/01_roles.sql
```


## Etape 0.3 : interface React de base

Commandes du front (dans `frontend/`) : `npm install`, `npm run dev`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

- `src/styles/app.css` : bloc `<style>` de la simulation copie tel quel, puis quelques ajouts en fin de fichier (polices, `#root`, vert assombri en mode clair pour le contraste AA, 16 px minimum sur telephone).
- `public/fonts/` : Sora et Inter (sous-ensemble latin, servis par Google Fonts), avec leurs licences OFL.
- `src/layout/` : `Shell.tsx` (barre laterale, navigation horizontale sur telephone) et la liste des routes dans `navigation.ts`.
- `src/components/` : `Panel`, `Kpi`, `Pill`, `Badge`, `Toast`, `DataTable`, `EmptyState`, `PageHeader`, `ThemeToggle` (choix clair/sombre memorise dans le navigateur). `Kpi`, `Badge`, `Toast` et `DataTable` serviront aux ecrans des etapes suivantes.
- `src/pages/` : `ComingSoon` pour les ecrans non developpes ; l'accueil affiche en plus l'etat de l'API.
- `src/i18n/fr.json` : tous les textes de l'interface.
- PWA : `vite-plugin-pwa` (manifest, icones `public/icons/`, cache de l'application ; `/api` et `/webhooks` exclus).
- Taille du chargement initial : environ 147 Ko compresses.

## Etape 0.4 : authentification et equipe

Mise en route : copier `.env.example` vers `.env`, renseigner `SECRET_KEY` (au moins 32 caracteres aleatoires), demarrer `db` et `redis`, puis `uv run alembic upgrade head`, `uv run python -m app.scripts.seed` et le serveur. Aucune migration nouvelle : l'etape utilise les tables de la migration `0001`.

Connexion de demonstration : `620000001` (proprietaire, Ygf) ou `620000002` (membre). En `CONNECTORS_MODE=fake`, le code a 6 chiffres est ecrit dans les journaux du serveur (`fake WhatsApp to ...`).

- API : `POST /api/v1/auth/request-code`, `POST /api/v1/auth/verify`, `GET /api/v1/me`, `POST /api/v1/auth/logout` (`app/api/v1/auth.py`, `app/deps.py`).
- Codes (`app/core/auth.py`) : stockes sous forme HMAC, valables 5 minutes, a usage unique, 5 essais, un nouveau code annule le precedent. 5 demandes par heure et par numero ; reponse identique pour un numero inconnu.
- Sessions (`app/core/security.py`) : dans Redis pendant 12 h, cookie `HttpOnly` et `SameSite=Lax` (`Secure` hors dev), en-tete `X-CSRF-Token` obligatoire pour modifier.
- Roles : les ecrans Suivi, Modeles IA et Abonnement sont reserves au proprietaire (`frontend/src/layout/navigation.ts`). Les futures routes API de ces ecrans devront verifier le role cote serveur.
- WhatsApp (`app/connectors/whatsapp.py`) : seul le fake existe ; l'envoi est refuse (503) en mode `live` ou avec `APP_ENV=prod`.
- `app/scripts/seed.py` : tenant JeunesCodeurs, deux comptes et deux validations en attente reprises de la simulation. Refuse en production.
- Les tests utilisent aussi Redis (base 1).

Limites actuelles : un utilisateur rattache a plusieurs tenants se connecte au plus ancien ; pas encore de gestion d'equipe a l'ecran, d'alerte de nouvelle connexion ni de limite par adresse IP.

## Dette a revoir

- `npm audit` : 4 alertes moderees (`glob` et `minimatch`, via `workbox-build` de `vite-plugin-pwa`). Elles concernent l'outil de build. Le correctif propose (`--force`) retrograde `vite-plugin-pwa` en 1.1.0 : non applique.
