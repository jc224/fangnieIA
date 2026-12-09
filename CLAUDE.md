# CLAUDE.md — FANGNI AI


## verification
- Relis le diff avant de conclure 

nb: commente seulement ce qui est utilise dans le code 
> Fichier à placer à la racine du dépôt. Claude Code le lit à chaque session.
> Documents de référence (dans `docs/`) :
> - `docs/CAHIER_DES_CHARGES.md` : le cahier des charges v0.1 (source de vérité fonctionnelle, identifiants RS-x, VE-x, HV-x…).
> - `docs/ARCHITECTURE.md` : structure du code, schéma PostgreSQL, flux.
> - `docs/PLAN.md` : étapes d'implémentation ordonnées, avec critères de fin.
> - `docs/ui-reference/simulation.html` : maquette validée par le client. **C'est le template UI à reproduire.**

## 1. Le produit en 5 lignes

FANGNI AI est un SaaS multi-tenant pour les PME et commerces de Guinée : une équipe d'agents IA (Réseaux sociaux, Vente, Rendez-vous, Support, Cahier des charges, Suivi) coordonnés par un orchestrateur. Web/PWA d'abord, en français (soussou surtout en vocal plus tard). Le LLM (API Claude) comprend et rédige ; le code vérifie et exécute ; **un humain valide toute action sensible**. Budget API : **moins de 5 $ par client et par mois**. Un seul développeur maintient le projet : la simplicité passe avant tout.

Ordre de réalisation (cahier des charges §3 et §14) : **module 1 = agent Réseaux sociaux** (page FANGNI sur Facebook et TikTok), **module 2 = agent Vente**, puis Rendez-vous, Support RAG, Cahier des charges, assistant vocal.

## 2. Règles d'or (à respecter à chaque modification)

1. **Simple d'abord.** Un backend monolithe FastAPI, un worker, une base, et un front React unique. Pas de microservices, pas de bus d'événements, pas de pattern « repository + service + unit of work » en couches. Une fonction claire vaut mieux qu'une classe abstraite. On n'ajoute une abstraction que quand il existe **deux** implémentations réelles (exception : les connecteurs externes, qui ont toujours une version `fake`).
2. **Aucune action sensible sans validation humaine** (HV-1, liste §7.4 du cahier) : publication, réponse publique, message privé, devis, lien de paiement, remise, annulation de rdv, suppression. L'outil crée une `approval_request` ; l'exécution réelle n'a lieu que lorsque son statut passe à `approved`. Un test le vérifie pour chaque outil sensible.
3. **Isolation des tenants.** Toute table métier a `tenant_id` + Row-Level Security PostgreSQL. Seules exceptions, documentées dans `docs/ARCHITECTURE.md` §3 : les tables globales `tenant`, `app_user`, `membership`, `login_code`, `webhook_event`, et `platform_session()` pour le super-admin, les webhooks et la purge. Ne jamais contourner la RLS autrement dans le code applicatif (le rôle `fangni_app` n'est pas propriétaire des tables et n'a pas `BYPASSRLS`). Test d'accès croisé obligatoire pour toute nouvelle table.
4. **Le LLM ne touche jamais les données.** Il appelle des outils typés (Pydantic, schéma JSON strict). Prix, créneaux, stocks viennent **toujours** d'un outil, jamais du modèle.
5. **Chaque appel LLM passe par `app/core/llm.py`** : choix du modèle, cache de prompt, comptage des jetons et du coût, plafond par tenant, journalisation dans `llm_call`. Aucun `anthropic.Anthropic()` ailleurs.
6. **Chaque intégration externe passe par `app/connectors/<nom>.py`** avec une implémentation réelle et une implémentation `Fake…` utilisée en dev et en test (`CONNECTORS_MODE=fake`). Rien ne part sur Facebook, TikTok, WhatsApp ou Djomy depuis les tests.
7. **Webhooks : acquitter vite, traiter en file.** Vérifier la signature, enregistrer l'événement (clé d'idempotence), répondre 200 en < 2 s, puis traiter dans le worker.
8. **Montants en GNF entiers** (`bigint`), jamais de `float` pour l'argent. Colonne `currency` (défaut `GNF`).
9. **Fuseau `Africa/Conakry` (UTC+0)** ; stocker en `timestamptz`.
10. **Pas de secret dans le dépôt.** Tout passe par variables d'environnement (`.env`, jamais commité ; `.env.example` à jour). Jetons OAuth chiffrés en base (Fernet / AES, clé dans l'environnement).

## 3. Stack (figée — ne pas en changer sans demander)

| Rôle | Choix |
|---|---|
| Langage | Python 3.12 |
| Dépendances | `uv` (`pyproject.toml` + `uv.lock`) |
| Backend / API | FastAPI + Pydantic v2 — **API JSON uniquement** (`/api/v1`) + webhooks |
| Front web | **React 18 + TypeScript + Vite** (dossier `frontend/`), React Router, TanStack Query, PWA via `vite-plugin-pwa` (Workbox), CSS de la simulation en CSS simple (pas de Tailwind, pas de bibliothèque de composants) |
| Types partagés | `openapi-typescript` génère `frontend/src/api/schema.ts` depuis l'OpenAPI de FastAPI |
| Base | PostgreSQL 16 + pgvector (pgvector utilisé à partir du module Support) |
| ORM / migrations | SQLAlchemy 2 (async, `asyncpg`) + Alembic |
| Tâches asynchrones et planification | Redis + **ARQ** (worker + tâches cron) |
| LLM | SDK officiel `anthropic` ; modèles `claude-haiku-5-5` (défaut) et `claude-sonnet-5-5` (rédaction longue) |
| HTTP sortant | `httpx` (async) |
| PDF / Word | WeasyPrint (HTML → PDF), `python-docx` |
| Tests | Backend : `pytest`, `pytest-asyncio`, `respx` (bouchons HTTP), base PostgreSQL de test. Front : `vitest` + Testing Library ; bout en bout : Playwright |
| Qualité | Backend : `ruff` (lint + format), `mypy` sur `app/core` et `app/agents`. Front : `eslint`, `prettier`, `tsc --noEmit` |
| Déploiement | Docker Compose sur VPS hosting.com (api, worker, postgres, redis, caddy qui sert aussi le build React), derrière Cloudflare |
| CI | GitHub Actions : backend (ruff, mypy, pytest) et front (eslint, tsc, vitest, build) |
| Erreurs | Sentry (optionnel via `SENTRY_DSN`), journaux JSON sur stdout |

Choix validé par Ygf le 9 déc. 2026 : **front en React, backend en Python**, conformément au cahier §6.3. Le front et le backend sont dans le même dépôt (monorepo simple). Le front ne contient **aucune logique métier** : il affiche et appelle l'API. Les types et les appels API sont écrits pour être réutilisés par l'application React Native de la V2.

Règles front pour rester simple :
- Pas de Redux ni de gestionnaire d'état global : l'état serveur passe par TanStack Query, l'état local par `useState`.
- Un dossier par écran dans `frontend/src/pages/`, des composants partagés dans `frontend/src/components/` (Panel, Kpi, Pill, Badge, Toast, Table, Kanban…).
- Un seul client HTTP (`frontend/src/api/client.ts`) typé par `schema.ts` ; ne jamais écrire les types d'API à la main.
- Textes de l'interface dans `frontend/src/i18n/fr.json` (prépare le soussou).

## 4. Structure du dépôt (résumé — détail dans `docs/ARCHITECTURE.md`)

```
app/                 # backend Python
  main.py            # création de l'app FastAPI, montage des routeurs
  config.py          # Settings (pydantic-settings), lu depuis l'environnement
  db.py              # moteur async, session, set_tenant()
  models/            # modèles SQLAlchemy, un fichier par domaine
  schemas/           # schémas Pydantic d'entrée/sortie de l'API
  core/              # llm.py, security.py, crypto.py, events.py, approvals.py, costs.py
  agents/            # orchestrator.py, social.py, sales.py, ... + tools/ + prompts/
  connectors/        # meta.py, tiktok.py, whatsapp.py, djomy.py, google_calendar.py, email.py
  api/v1/            # routes JSON, une par domaine
  api/webhooks/      # meta, tiktok, whatsapp, djomy
  worker.py          # configuration ARQ : tâches et crons
migrations/          # Alembic
tests/               # tests backend
frontend/            # front React + TypeScript + Vite
  src/api/           # client.ts, schema.ts (généré), hooks TanStack Query par domaine
  src/components/    # composants repris de la simulation
  src/pages/         # un dossier par écran
  src/styles/app.css # CSS extrait de la simulation
  src/i18n/fr.json
docs/
docker/ , compose.yaml , compose.prod.yaml , Caddyfile
```

## 5. Conventions de code

- Code, noms de variables et de tables **en anglais** ; textes affichés, prompts et messages aux utilisateurs **en français**. Libellés du front regroupés dans `frontend/src/i18n/fr.json` (prépare le soussou).
- Typage partout ; schémas d'entrée/sortie Pydantic ; fonctions `async` pour l'I/O.
- Un fichier ≈ un sujet ; viser < 300 lignes par fichier, < 50 lignes par fonction.
- Erreurs métier : exceptions dans `app/core/errors.py`, traduites en réponses HTTP en un seul endroit.
- Pas de logique métier dans le front : les calculs (score, totaux de devis, KPI) sont faits par l'API.
- Les prompts système vivent dans `app/agents/prompts/<agent>.md`, **figés** (aucune date, aucun identifiant variable dedans) pour profiter du cache de prompt ; le contexte variable va dans le message utilisateur.
- Boucle d'agent bornée : **8 appels d'outils maximum par tour**, puis transfert à un humain.
- Chaque événement important est écrit dans la table `event` (journal append-only, base du futur ML) via `core/events.py:record()`.
- Migrations : une migration Alembic par changement de schéma, jamais de modification d'une migration déjà appliquée en prod. Toute nouvelle table métier inclut sa politique RLS dans la migration.
- Commits courts au présent, en français ou en anglais, un sujet par commit.

## 6. Interface : reproduire la simulation

La simulation `docs/ui-reference/simulation.html` est validée. Reprendre :
- Les **variables CSS** (`--bg`, `--pan`, `--ink`, `--gold` #f2b705 « or kola », `--red` #c8102e, `--grn` #0a7f4b, mode clair/sombre via `light-dark()`), les polices **Sora** (titres) et **Inter** (texte), auto-hébergées dans `frontend/public/fonts/`.
- La **mise en page** : barre latérale noire chaude (232 px) + zone principale sur ordinateur ; sur téléphone, navigation horizontale défilante en haut et une colonne.
- Les **composants** : `panel`, `kpi`, `pill` (gold/red/grn), badge rouge du nombre de validations, toast, tableaux, kanban.
- La **navigation** : Orchestrateur (accueil + chat), Réseaux sociaux, Vente, Rendez-vous, Cahier des charges, Support, Suivi, Assistant vocal ; section « Pilotage » : Validations, Modèles IA, Abonnement.
- Extraire le CSS de la simulation dans `frontend/src/styles/app.css` sans le réécrire, puis transformer chaque bloc HTML répété de la simulation en composant React. Les écrans non encore développés restent visibles dans la navigation avec un état « Bientôt disponible ».
- Contraintes : police ≥ 16 px sur mobile, contraste WCAG AA, page initiale < 300 Ko compressés (3G).

## 7. Commandes

```bash
uv sync                                   # installer
docker compose up -d db redis             # services locaux
uv run alembic upgrade head               # migrations
uv run python -m app.scripts.seed         # données de démo (tenant JeunesCodeurs)
uv run uvicorn app.main:app --reload      # serveur web
uv run arq app.worker.WorkerSettings      # worker
uv run pytest -q                          # tests backend
uv run ruff check . && uv run ruff format --check . && uv run mypy app

cd frontend
npm install
npm run dev                               # front sur http://localhost:5173 (proxy /api vers :8000)
npm run gen:api                           # régénère src/api/schema.ts depuis l'OpenAPI
npm run lint && npm run typecheck && npm test
```

## 8. Définition de « terminé » pour une tâche

- Le critère de fin de l'étape de `docs/PLAN.md` est atteint et démontrable.
- Tests ajoutés (unitaires + au moins un test d'intégration du parcours) ; `pytest`, `ruff`, `mypy` verts côté backend, `eslint`, `tsc`, `vitest` verts côté front.
- Si l'API change : `schema.ts` régénéré et commité.
- Migration Alembic fournie si le schéma change, avec RLS.
- `.env.example` et `docs/` mis à jour si une variable ou un comportement change.
- Aucune action sensible exécutable sans `approval_request` approuvée.

## 9. Ce qu'il ne faut pas faire

- Ajouter une dépendance lourde sans accord explicite : côté backend Celery, Kafka, Kubernetes, LangChain, frameworks d'agents ; côté front Redux, Next.js, Tailwind, bibliothèques de composants (MUI, Ant…).
- Appeler directement une API externe depuis un agent ou une route (toujours via `connectors/`).
- Inventer des endpoints ou des champs d'API tiers : vérifier la documentation officielle (Meta Graph API, TikTok Content Posting API, Djomy, Google Calendar) et noter la version utilisée en commentaire. Si la documentation manque (cas Djomy), coder contre le `Fake` et laisser un `TODO(djomy-doc)`.
- Envoyer des messages privés non sollicités, aspirer des profils, créer de faux comptes (cahier §3 bis.4).
- Mettre en production un modèle ML ou un nouveau prompt sans validation du super-admin.


claude comment tu dois travailler
Ne fais jamais le travail toi-seule.
Delegue toujours a des *sub-agents.
Nutilise pas constament oppus.
Utilise *sonnet 5.5 pour les tache les plus simple.

#Routage des models
- code simple,resume ->  sonnet 5.5
- Architecture, refacto -> sonnet 5.1
- CONTXTE MINIMAL pour chaque sub-agent
- Resume chaque resultat en 3 lignes
- pas trop de commenentaire de le code source 
- documenter chaque passage dans le readme
- n'utilise pas demojins dans le projet 
- un code professionnel bien structure pas de code inutilise juste ce quon na reelement besoin 