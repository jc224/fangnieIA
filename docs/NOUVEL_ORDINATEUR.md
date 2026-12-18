# Reprendre Fangnie sur un autre ordinateur

Guide pour cloner le depot, demarrer le projet et reprendre Claude Code. Etat du projet : `docs/ETAT_DU_PROJET.md`. Historique Claude : `docs/HISTORIQUE_CLAUDE.md`.

## 1. Prerequis

- Git, Docker Desktop (doit etre lance avant toute commande `docker`), Node.js 22 (ou plus recent) avec npm.
- uv (https://docs.astral.sh/uv/) : il installe Python 3.12 tout seul, pas besoin de l'installer a part.
- Claude Code (voir la documentation officielle pour l'installation).
- Ports libres : 5433 (PostgreSQL), 6379 (Redis), 8000 (API), 5173 (front).

## 2. Cloner

```bash
git clone https://github.com/jc224/fangnieIA.git
cd fangnieIA
```

Le dossier peut avoir n'importe quel chemin ; il influence seulement le nom du dossier d'historique Claude (voir `docs/HISTORIQUE_CLAUDE.md`).

## 3. Creer le `.env`

```bash
cp .env.example .env
```

Le `.env` n'est pas dans git. Les valeurs secretes se transferent par un moyen prive (cle USB, gestionnaire de mots de passe), jamais par mail ou messagerie. Variables a renseigner (noms seulement) :

- Obligatoires en local : `SECRET_KEY` (32 caracteres aleatoires minimum), `FANGNI_OWNER_PASSWORD`, `FANGNI_APP_PASSWORD`, `FANGNI_PLATFORM_PASSWORD` (puis les memes mots de passe dans `DATABASE_URL`, `DATABASE_OWNER_URL`, `DATABASE_PLATFORM_URL`).
- `TOKEN_ENC_KEY` : cle de chiffrement des jetons Facebook et TikTok. Pour retrouver les comptes deja connectes, il faut la meme valeur que sur l'ancien ordinateur.
- `CONNECTORS_MODE` : `fake` pour travailler sans rien envoyer ; `live` pour les vrais comptes.
- Mode `live` : `ANTHROPIC_API_KEY`, `META_APP_ID`, `META_APP_SECRET`, `META_LOGIN_CONFIG_ID`, `META_WEBHOOK_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TOKEN`, `WHATSAPP_TENANT_SLUG`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `DJOMY_API_KEY`, `DJOMY_SECRET`.
- Facultatives : `SENTRY_DSN`, `SEED_OWNER_PHONE`, `SEED_MEMBER_PHONE`, `DATA_DIR`, `APP_BASE_URL`, `API_BASE_URL` et les autres de `.env.example`.

## 4. Demarrer

```bash
uv sync                                  # dependances Python (installe Python 3.12 si besoin)
docker compose up -d db redis            # PostgreSQL 16 + Redis ; les roles sont crees par docker/initdb
uv run alembic upgrade head              # migrations
uv run python -m app.scripts.seed        # donnees de demonstration (refuse en production)
uv run uvicorn app.main:app --reload     # API sur http://localhost:8000
uv run arq app.worker.WorkerSettings     # worker, dans un second terminal
cd frontend
npm install
npm run dev                              # front sur http://localhost:5173 (proxy /api et /webhooks)
```

Controle : `uv run pytest -q`.

Points d'attention :

- Docker Desktop doit tourner, sinon `docker compose` echoue.
- Les mots de passe des roles PostgreSQL sont fixes a la creation du volume : si vous les changez dans `.env` apres le premier `docker compose up`, supprimer le volume (`docker compose down -v`, efface la base locale) puis recommencer.
- WeasyPrint (PDF des devis) ne fonctionne pas nativement sous Windows : sans Pango, l'API repond « La creation de PDF n'est pas disponible sur ce serveur ». Pour tester les devis PDF, faire tourner l'API dans Docker avec `docker/Dockerfile` (qui installe Pango). Commandes proposees, non verifiees pour ce guide :

```powershell
(Get-Content .env) -replace 'localhost','host.docker.internal' | Set-Content .env.docker
docker build -f docker/Dockerfile -t fangni-app .
docker run --rm -p 8000:8000 --env-file .env.docker fangni-app
```

  (`.env.docker` est ignore par git ; arreter avant `uvicorn` local pour liberer le port 8000.)
- Alternative Windows documentee dans `README.md` (etape 2.3) : MSYS2 + Pango et `WEASYPRINT_DLL_DIRECTORIES`, non essayee.

## 5. Ce qui ne passe pas par git

- **Base de donnees locale** : elle reste sur l'ancien ordinateur. Le seed recree la demonstration. Pour emporter les vraies donnees, exporter la base de l'ancien poste (`docker compose exec db pg_dump -U postgres fangni > fangni.sql`), transferer le fichier en prive et l'importer sur le nouveau, apres les migrations ou sur un volume vide.
- **Fichiers `data/`** (photos, devis PDF, `DATA_DIR`) : ignores par git, a copier avec la base si necessaire.
- **Jetons Facebook et TikTok** : ils sont chiffres en base avec `TOKEN_ENC_KEY`. Soit reconnecter les comptes depuis l'ecran Reseaux sociaux, soit exporter la base et garder la meme `TOKEN_ENC_KEY`.
- **Tunnel public** : a recreer sur le nouvel ordinateur (l'URL change). Le tunnel doit viser le port 5173 (proxy Vite) ; voir `docs/SETUP_META_TIKTOK.md` §1.4.
- **Webhooks Meta** : mettre a jour l'URL de rappel `<DOMAINE>/webhooks/meta` dans la console Meta (produits Webhooks et WhatsApp) quand le tunnel change. Le jeton de verification doit etre egal a `META_WEBHOOK_VERIFY_TOKEN`.
- **Historique Claude Code** : voir `docs/HISTORIQUE_CLAUDE.md`.
- Le code non commite de l'ancien ordinateur (voir `git status` sur place) : le commiter et le pousser avant de changer, sinon il n'existe pas sur l'autre.
