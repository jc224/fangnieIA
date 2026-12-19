# Fangnie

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
- WhatsApp (`app/connectors/whatsapp.py`) : en `CONNECTORS_MODE=live`, envoi reel par la Cloud API (v25.0, `POST /{phone-number-id}/messages`) avec `WHATSAPP_PHONE_NUMBER_ID` et `WHATSAPP_TOKEN` ; le fake reste le mode par defaut et l'envoi est refuse (503) avec `APP_ENV=prod` hors mode `live`. Le code de connexion part par le modele d'authentification `fangnie_code_connexion` (langue `fr`, bouton « copier le code »), nom regle par `WHATSAPP_LOGIN_TEMPLATE` ; vide, le code part en texte libre, livre seulement dans les 24 h suivant un message de la personne (numero de test sans modele approuve). Les relances par leurs modeles, les autres messages en texte libre, donc seulement dans la fenetre de 24 h. Un echec d'envoi donne `MessagingUnavailable` (503) sans jeton ni contenu dans l'erreur. Les modeles doivent etre crees et approuves dans la console Meta ; la reception (webhook) n'est pas branchee.
- `app/scripts/seed.py` : tenant JeunesCodeurs, deux comptes et deux validations en attente reprises de la simulation. Refuse en production.
- Les tests utilisent aussi Redis (base 1).

Limites actuelles : un utilisateur rattache a plusieurs tenants se connecte au plus ancien ; la gestion d'equipe a l'ecran et l'alerte de nouvelle connexion sont reportees.

Complements : `require_owner` (`app/deps.py`) pour les futures routes reservees au proprietaire, et 20 demandes de code par heure et par adresse IP (configuration du proxy a faire au deploiement, `docs/ARCHITECTURE.md` §6 ter).

## Etape 0.5 : journal, couche LLM, couts et validations

Mise en route : `uv sync` (nouvelle dependance : `anthropic`), redemarrer l'API, puis lancer le worker (`uv run arq app.worker.WorkerSettings`) : sans lui, une demande validee reste en attente d'execution. Aucune migration nouvelle.

- `app/core/events.py` : journal `event`, ecrit dans la meme transaction que le changement.
- `app/core/llm.py` : seul appel a l'API Claude. Haiku 5.5 par defaut, Sonnet 5.5 pour la redaction, cache du prompt systeme, bascule sur l'autre modele en cas de panne, journal `llm_call` et `usage_cost`. A 100 % du plafond mensuel : Haiku seul ; a 120 % : aucun appel.
- `app/core/costs.py` : tarifs officiels (releves le 9/12/2026), plafonds et rapport super-admin. A 80 % : evenement `budget.alert` et message WhatsApp.
- `app/core/approvals.py` : demandes, decisions, execution par le worker (une seule tentative), expiration apres 24 h.
- API : `GET/PATCH /api/v1/approvals`, `/approve`, `/reject` ; `GET /api/v1/admin/costs` (super-admin).
- Front : ecran Validations (badge rafraichi toutes les 30 s) et ecran Couts (`/admin`).
- Il n'y a pas encore d'executeur reel : en mode fake l'envoi est seulement ecrit dans les journaux du worker.

Essais :

```bash
uv run python -m app.scripts.demo_approval   # cree une demande factice
uv run python -m app.scripts.llm_check       # un appel reel, exige ANTHROPIC_API_KEY
```

## Etape 0.6 : connexion Facebook et TikTok

Mise en route : `uv sync` (nouvelles dependances : `cryptography`, `respx` pour les tests), renseigner `TOKEN_ENC_KEY` dans `.env` (voir `.env.example`), `uv run alembic upgrade head` (migration `0003`), puis redemarrer l'API et le worker.

- `app/connectors/meta.py` et `tiktok.py` : connexion OAuth reelle et version fake (aucun appel a Facebook ni a TikTok en `CONNECTORS_MODE=fake`). Aucune publication ni aucun message n'est envoye a cette etape.
- `app/core/social.py` et `app/api/v1/social.py` : connexion reservee au proprietaire, jetons chiffres (`app/core/crypto.py`), table `social_account` avec RLS.
- `app/api/webhooks/meta.py` : verification `hub.challenge`, signature `X-Hub-Signature-256`, enregistrement unique puis traitement par le worker.
- Front : ecran Reseaux sociaux, panneau Comptes.
- `docs/PLATFORMS.md` : autorisations demandees et demarches (revue Meta, audit TikTok).

## Etape 1.1 : profil et calendrier editorial

Mise en route : `uv run alembic upgrade head` (migration `0004`), puis redemarrer l'API et le worker. Une vraie generation exige `ANTHROPIC_API_KEY` ; aucune nouvelle variable.

- Ecran `/reseaux/reglages` : activite, ton, objectifs, offre, horaires et sujets interdits (`tenant.business_profile`, modifiable par le proprietaire).
- Ecran Reseaux sociaux : bouton « Generer la semaine » (8 brouillons sur les 7 jours a partir de demain), formulaire « Nouvelle publication » (modele de redaction seulement si coche), calendrier. Commentaires et statistiques arrivent aux etapes 1.4 et 1.5.
- La generation ne publie rien : voir l'etape 1.2.
- `app/agents/` : boucle bornee a 8 appels d'outils puis transfert humain (`base.py`), outils `proposer_calendrier` et `rediger_publication` (schemas stricts, montants absents du profil refuses), prompt fige `prompts/social.md`.
- API : `GET/PUT /api/v1/social/profile`, `GET/POST /api/v1/social/posts`, `POST /api/v1/social/calendar`.
- Worker : generation chaque dimanche a 18 h (heure de Conakry), avec message WhatsApp au gerant.
- Demarches Meta et TikTok : `docs/SETUP_META_TIKTOK.md`.

## Controle des mentions commerciales (complement de l'etape 1.1)

- `app/core/claims.py` : controle deterministe, sans appel au modele, qui signale dans un brouillon ce que le profil ne justifie pas : « gratuit », « garanti », « offert » appliques a autre chose que dans le profil, « sans engagement » et « sans frais », remboursement, remise, promotion, pourcentage, formules de prix et montants absents.
- Texte, version soussou, appel a l'action et hashtags sont controles. Les sujets interdits du profil ne justifient rien.
- Calcule a chaque lecture : les brouillons deja en base sont signales, sans migration de donnees. Visible dans le calendrier et dans Validations.
- Limites : seules les formulations francaises listees sont reconnues. Une promesse formulee autrement ou en soussou passe inapercue. « Demo gratuite » dans le profil autorise « demo gratuite » mais signale « demonstration gratuite » (faux positif volontaire). La relecture humaine reste le controle.
- Le prompt `app/agents/prompts/social.md` interdit ces mentions.

## Etape 1.2 : validation et publication Facebook (avec connecteur simule)

Mise en route : `uv run alembic upgrade head` (migration `0005`), puis redemarrer l'API et le worker. Nouvelles variables : `DATA_DIR` (dossier des photos, `data` par defaut) et, en mode `live`, `META_LOGIN_CONFIG_ID`.

- Calendrier : photo facultative (JPEG ou PNG, 4 Mo au plus), puis « Envoyer en validation » (choix de la page s'il y en a plusieurs). Seul Facebook est concerne ; TikTok arrive a l'etape 1.3.
- La demande `publish_facebook` contient le message complet (texte, appel a l'action, hashtags) et la photo. Il est modifiable tant qu'elle est en attente ; seul le message valide est envoye. Un refus marque la publication « Refuse », une expiration (24 h) la remet en brouillon.
- Envoi (`app/core/publication.py`) : programmation native Facebook entre 11 minutes et 29 jours ; sinon le cron de 5 minutes publie a l'heure (une heure deja passee part des la validation).
- Une seule tentative par publication. Echec, envoi interrompu ou publication non confirmee 15 minutes apres l'heure : statut « Echec » et message WhatsApp au gerant, a verifier sur la page avant tout renvoi.
- `app/connectors/meta.py` : `publish_post` et `is_published` (reel et fake). `app/core/media.py` et `storage.py` : photos (`media_asset`, RLS).
- API : `POST /api/v1/social/posts/{id}/submit`, `PUT /api/v1/social/posts/{id}/photo` (fichier brut), `GET /api/v1/social/media/{id}`.
- Connexion Meta : `config_id` de Facebook Login for Business a la place de `scope`.
- Pages publiques (brouillons a completer) : `frontend/confidentialite.html`, `conditions.html`, `suppression-donnees.html`. Le proxy Vite transmet aussi `/webhooks`.
- Non verifie : la publication sur une vraie page (critere de fin de l'etape 1.2, qui reste ouverte).

## Etape 1.4 : commentaires et Messenger

Mise en route : `uv run alembic upgrade head` (migration `0006`) **avant** de redemarrer l'API puis le worker. Aucune nouvelle variable.

- Les webhooks Meta (`feed` et `messages`) creent des lignes `social_interaction` (RLS). Les reponses de la page, les echos, les modifications et les reactions sont ignores.
- `app/agents/orchestrator.py` : d'abord des regles sans modele (STOP ou ARRET, personne ayant demande l'arret, piece jointe sans texte, lien ou repetition, fenetre de 24 h depassee), puis classification Haiku (intention, urgence, confiance).
- Transfert a une personne (alerte WhatsApp) : STOP, spam, injure, confiance inferieure a 0,6, reclamation, urgence, assistant indisponible. Reclamations et urgences ont une reponse proposee ; STOP, messages ambigus et spam n'en ont pas. Un commentaire injurieux ou indesirable donne une demande de masquage.
- Aucune reponse ne part sans validation (`reply_comment`, `reply_message`, `hide_comment`), une seule tentative par commentaire ou message. Un message prive n'est envoye que dans les 24 h suivant le dernier message de la personne (marge de 5 minutes) et la demande expire avec cette fenetre. Aucun message n'est envoye a quelqu'un qui n'a pas ecrit.
- Le texte recu est traite comme une donnee non fiable : transmis en JSON, avec des outils qui enregistrent seulement un resultat. Les montants et liens absents du profil sont refuses dans les reponses proposees, et le controle des mentions commerciales s'y applique.
- Le contenu des messages n'est ni journalise ni copie dans les notifications ou le journal `event`.
- Ecrans : « Commentaires classes par l'IA » dans Reseaux sociaux ; message recu affiche dans Validations. API : `GET /api/v1/social/interactions`.
- Les tests ignorent desormais le fichier `.env` (`tests/conftest.py`).

Limites : la langue et les horaires ne sont pas filtres ; apres un STOP, plus aucune reponse n'est proposee a la personne, qui doit etre traitee a la main sur Facebook ; une reponse deja donnee sur Facebook ne retire pas la demande en attente ; Non verifie sur une vraie page : le critere de fin de l'etape reste ouvert.

## Etape 1.4 : annonce de l'assistant et duree de conservation

Aucune migration. Redemarrer le worker. Variable facultative `CONVERSATION_RETENTION_MONTHS` (24 par defaut, 1 au minimum) ; la page `confidentialite.html` annonce 24 mois et doit suivre si elle change.

- Accueil (cahier 11.2) : tant qu'aucune reponse privee n'est partie vers une personne, le brouillon Messenger commence par l'annonce de l'assistant IA et la facon de demander un humain (`app/core/replies.py`). L'annonce fait partie du texte soumis a validation : rien n'est envoye sans approbation, et le validateur la voit.
- Purge (cahier 11.1) : chaque jour a 3 h 30, `app/core/retention.py` traite un tenant a la fois sous RLS. Les commentaires et messages trop anciens sont supprimes ; brouillons et textes valides des demandes liees sont effaces (la trace de la decision reste) ; les reponses proposees dans `tool_call` sont videes.
- Apres un STOP, la ligne est gardee sans texte ni nom, pour que la personne reste ignoree.

Limites : deux messages recus avant la premiere validation portent chacun l'annonce ; les reponses donnees directement sur Facebook ne sont pas connues. La duree n'est pas reglable par tenant.

## Etape 1.5 : prospects et statistiques

Mise en route : `uv run alembic upgrade head` (migration `0007`) **avant** de redemarrer l'API puis le worker. Aucune nouvelle variable. En mode `live`, ajouter l'autorisation `read_insights` a la configuration Facebook Login for Business puis reconnecter la page ; sans elle, portee, vues et clics restent vides.

- Prospects : un commentaire ou un message classe « vente » (confiance d'au moins 0,6) cree une fiche (`contact` et `lead`, RLS) reliee a l'interaction d'origine, une seule par personne. La creation est faite par le code (`app/core/leads.py`) a partir du classement existant, sans appel supplementaire au modele. Aucun profil n'est consulte.
- Invitation en prive : pour un nouveau prospect venu d'un commentaire, une demande `send_private_reply` (texte fixe, modifiable) est ajoutee dans Validations. Rien ne part sans validation ; un seul envoi, dans les 7 jours suivant le commentaire, jamais apres un STOP. L'envoi passe la fiche a « Contacte ».
- Ecran Vente : liste des prospects (`GET /api/v1/leads`). Qualification et score arrivent a l'etape 2.1.
- Statistiques : cron quotidien a 2 h (`app/core/statistics.py`) sur les publications Facebook publiees par Fangnie depuis moins de 90 jours. Ecran Reseaux sociaux : tableau par publication, top 3 et flop 3 des 7 derniers jours classes par interactions (reactions, commentaires, partages, clics). Une valeur que Facebook ne donne pas est affichee « - ». API : `GET /api/v1/social/statistics`.
- Conservation : une fiche prospect est effacee 24 mois apres le dernier message de la personne.
- Limites : les publications faites directement sur Facebook ne sont pas suivies ; les prospects par publication ne comptent que les commentaires recus apres cette migration et apres le premier releve ; en mode `fake`, les statistiques sont vides ou nulles. Non verifie sur une vraie page : l'etape reste ouverte.

## Etape 2.1 : fiches prospects et qualification

Mise en route : `uv run alembic upgrade head` (migration `0009`) **avant** de redemarrer l'API puis le worker. Aucune nouvelle variable ni dependance.

- Agent Vente (`app/agents/sales.py`, Haiku) : en conversation privee, une question a la fois (besoin, budget, delai, decideur). L'outil `maj_qualification` enregistre seulement ce que la personne a dit et propose la reponse. Aucune reponse ne part sans validation, sur Messenger comme sur WhatsApp, et seulement dans les 24 h.
- Fiche complete : le prospect passe a « Qualifie ».
- Score par regles (`app/core/scoring.py`) : interactions, budget connu, delai de moins d'un mois, origine. Chaud a partir de 75, tiede a partir de 40, froid en dessous.
- Ecran Vente : liste triee par score et fiche detaillee avec les facteurs du score.
- Commentaire puis Messenger : a l'envoi de l'invitation privee, l'identifiant Messenger renvoye par Meta est rattache au prospect ; une fiche Messenger deja creee est fusionnee.
- WhatsApp (connecteur simule, `CONNECTORS_MODE=fake`) : `uv run python -m app.scripts.simulate_whatsapp +224620000099 "Mariama" "C'est combien ?"`.
- Limites : sans invitation envoyee, une personne qui commente puis ecrit en prive donne deux fiches ; WhatsApp n'est pas rapproche de Facebook. La fiche n'est pas modifiable a la main. Le rattachement par `recipient_id` n'est pas verifie sur une vraie page.

## Etape 2.1 bis : reception WhatsApp

- `/webhooks/meta` accepte aussi l'objet `whatsapp_business_account` (meme signature, meme stockage idempotent, traitement par le worker). Les textes recus sur `WHATSAPP_PHONE_NUMBER_ID` sont rattaches au tenant `WHATSAPP_TENANT_SLUG` (V1 mono-tenant) et suivent le parcours Messenger : prospect, qualification, reponse en validation, relances. Statuts et messages non texte sont ignores.
- L'envoi reutilise le connecteur reel et la fenetre de 24 h existants. Configuration Meta : `docs/SETUP_META_TIKTOK.md` §1.4 bis.
- Tests : `tests/integration/test_whatsapp_webhook.py`. Reste a tester en reel : reception d'un vrai message sur le numero.

## Etape 2.2 : relances planifiees

Mise en route : `uv run alembic upgrade head` (migration `0010`) **avant** de redemarrer l'API puis le worker. Aucune nouvelle variable ni dependance.

- Planification (`app/core/followups.py`) : quand une reponse privee validee part vers un prospect, des relances J+1, J+3 et J+7 sont creees (`follow_up`, RLS). J+1 est avancee a 20 h apres le dernier message du prospect (jamais moins de 4 h apres la reponse) pour tenir dans la fenetre de 24 h.
- Validation (`app/core/followup_sending.py`) : toutes les 5 minutes, le worker transforme chaque relance echue en demande `send_follow_up`. Rien ne part sans approbation.
- Fenetre de 24 h : a l'interieur, texte libre et modifiable ; apres, WhatsApp n'utilise qu'un modele approuve (`fangnie_relance_d1`, `d3`, `d7`), non modifiable. Messenger n'a pas de modele : seule la relance J+1 est prevue, et elle est annulee hors fenetre.
- Arret : tout message ou commentaire de la personne annule les relances restantes et retire la demande en attente ; apres un STOP, plus aucune. Une nouvelle sequence commence a la reponse suivante.
- Ecran Vente : relances de la fiche et leur etat. Un refus abandonne une seule relance.
- Essai en mode `fake` : simuler un message WhatsApp, valider la reponse, puis attendre l'echeance.
- Essai reel du 10 decembre 2026 sur Messenger : message recu, reponse puis relance J+1 validees et envoyees. Echeance de la relance avancee a la main ; annulation par une reponse verifiee par les tests seulement.
- Limites : textes de relance fixes ; modeles non soumis a Meta (connecteur simule) ; l'accord explicite exige par Meta pour les messages marketing WhatsApp n'est pas encore enregistre ; une reponse donnee directement hors de Fangnie n'arrete pas les relances.

## Etape 2.3 : catalogue et devis PDF

Mise en route, API et worker arretes : `uv sync` (nouvelle dependance `weasyprint`), `uv run alembic upgrade head` (migration `0011`), `uv run python -m app.scripts.seed` (ajoute le catalogue de test et les reglages au tenant de demonstration existant, sans rien ecraser), puis redemarrer l'API et le worker.

WeasyPrint a besoin de bibliotheques systeme (Pango). Sans elles, l'application demarre mais la creation d'un devis repond « La creation de PDF n'est pas disponible sur ce serveur ». L'image `docker/Dockerfile` et la CI les installent. Sous Windows, la documentation de WeasyPrint indique : installer MSYS2, `pacman -S mingw-w64-x86_64-pango`, puis definir la variable d'environnement `WEASYPRINT_DLL_DIRECTORIES=C:\msys64\mingw64\bin` avant de lancer l'API et le worker (variable systeme, pas `.env` ; non essaye ici).

**Les prix du catalogue de test sont fictifs** (`DEMO_CATALOG` dans `app/scripts/seed.py`) : le gerant doit les remplacer avant tout devis reel.

- Catalogue (`/vente/catalogue`, `app/core/catalog.py`) : ajout, modification, retrait et import CSV (colonnes `nom`, `prix`, `unite`, `description`, `a_partir_de` ; separateur `;` ou `,` ; un nom existant est mis a jour dans les seules colonnes remplies ; tout ou rien). Reserve au gerant. L'ecran affiche le tableau en pleine largeur ; l'ajout, la modification, l'import et les reglages des devis s'ouvrent dans une fenetre (`frontend/src/components/Modal.tsx`).
- Reglages des devis, au meme endroit : nom et adresse de l'entreprise, validite (15 jours), acompte (50 %), couleur.
- Devis (`app/core/quotes.py`) : depuis la fiche prospect ou par l'agent Vente (outils `chercher_produit`, `obtenir_prix`, `generer_devis`). Les prix viennent uniquement du catalogue et sont copies dans le devis ; numero `D-AAAA-0001` unique par tenant ; PDF conserve dans `DATA_DIR`.
- Envoi (`app/core/quote_sending.py`) : demande `send_quote` ; rien ne part sans approbation. Le PDF est envoye sur WhatsApp (simule) ou Messenger, dans les 24 h suivant le dernier message prive du prospect ; sinon le devis passe a « non envoye » et reste telechargeable. Une fois envoye, le prospect passe a « Devis envoye » et les relances sont planifiees.
- La fausse demande de devis du jeu de demonstration est retiree (aucun devis derriere elle) ; si elle existe encore dans une base, la refuser.
- Prix inventes : toute reponse proposee (commentaire ou message) contenant un montant absent du profil, du catalogue et des devis du prospect est bloquee et transferee a une personne.
- Presentation des montants : un montant ecrit sans separateur (`3500000 GNF`) est regroupe par milliers (`3 500 000 GNF`) dans la reponse proposee, apres le controle des prix.
- API : `GET/POST /api/v1/catalog/products`, `PUT /api/v1/catalog/products/{id}`, `POST /api/v1/catalog/import` (fichier brut), `GET/PUT /api/v1/catalog/quote-settings`, `GET/POST /api/v1/quotes`, `GET /api/v1/quotes/{id}/pdf`.
- Limites : le controle des montants ne verifie pas qu'un prix du catalogue est attribue au bon produit, et ne lit pas les montants ecrits en toutes lettres ; pas de taxe ni de remise ; envoi sur Messenger non essaye sur une vraie page ; les devis et le nom du client qu'ils portent ne sont pas effaces par la purge de conservation (a trancher).

## Etape 2.4 : paiement Djomy

Mise en route, API et worker arretes : `uv run alembic upgrade head` (migration `0012`), puis redemarrer l'API et le worker (reconstruire l'image si l'on utilise Docker). Aucune dependance nouvelle. Variables : `DJOMY_API_KEY` (clientId), `DJOMY_SECRET` (clientSecret), `DJOMY_BASE_URL`, `SUBSCRIPTION_SUSPENSION` (`false` par defaut).

- Connecteur (`app/connectors/djomy.py`) : ecrit d'apres la documentation officielle v1.0 (`https://developers.djomy.africa/documentation/openapi-partner.json`, lue le 10 decembre 2026) : liens de paiement `/v1/links`, jeton `/v1/auth`, en-tete `X-API-KEY`, signature `X-Webhook-Signature`. **Jamais essaye contre Djomy** : compte marchand pas encore ouvert. A verifier avec la sandbox (`TODO(djomy-doc)`) : l'adresse de production et le contenu exactement signe.
- Devis (`app/core/payments.py`) : sur la fiche prospect, « Demander l'acompte » ou « Demander le paiement total » (puis « Demander le solde ») cree une demande `create_payment_link`. Le lien n'est cree et envoye qu'apres validation. Le montant vient du devis. Un seul lien ouvert par devis ; il expire apres 7 jours au plus.
- Confirmation : `POST /webhooks/djomy` verifie la signature, enregistre l'evenement (une fois par `eventId`) et repond ; le worker interroge ensuite Djomy et ne marque « paye » que si Djomy confirme un montant suffisant en GNF. Une verification toutes les 5 minutes rattrape les notifications perdues.
- Apres paiement : devis « acompte paye » ou « paye », prospect « gagne », relances annulees, et un recu propose dans Validations (`send_receipt`) : il ne part qu'apres validation, et seulement dans les 24 h suivant le dernier message du prospect.
- Abonnement (`app/core/billing.py`, ecran `/abonnement`, reserve au gerant) : facture du mois pour les offres Essentiel (150 000 GNF) et Pro (350 000 GNF), creee chaque jour a 6 h ou a l'ouverture de l'ecran. « Payer » vaut validation du lien. Impayee apres 7 jours : « en retard » ; les agents ne s'arretent que si `SUBSCRIPTION_SUSPENSION=true`.
- Essai en mode `fake` : definir `DJOMY_SECRET`, valider un devis puis le lien, puis `uv run python -m app.scripts.simulate_djomy_payment FAKE-xxxx orange_money` (la reference est la fin de l'adresse du lien).
- API : `POST /api/v1/quotes/{id}/payment-link`, `GET /api/v1/payments`, `GET /api/v1/subscription`, `POST /api/v1/subscription/invoices/{id}/pay`.
- Limites : en mode `live` sans identifiants Djomy, la demande validee echoue (aucun lien factice n'est envoye) ; **un seul compte marchand pour toute la plateforme**, donc l'argent des devis des clients arrive sur le compte de Fangnie (a trancher avant tout client reel) ; ni remboursement ni annulation de lien ; pas de facture PDF.

Verifie le 10 decembre 2026 : une semaine de publications (11 au 15 decembre) validee et programmee sur la vraie page Facebook.

## Etape 1.3 : TikTok et videos (avec connecteur simule)

Mise en route : `uv run alembic upgrade head` (migration `0008`) **avant** de redemarrer l'API puis le worker. Variables facultatives : `VIDEO_MAX_MB` (100 par defaut, 1024 au plus) et `TIKTOK_AUDITED` (`false` ; a passer a `true` seulement apres l'audit TikTok). Aucune dependance nouvelle.

- Ecran `/reseaux/video` (« Importer une video », ou « Preparer la publication » sur un brouillon TikTok) : import MP4 ou MOV depuis le telephone, apercu, proposition de legende et de hashtags a partir d'une description (le modele ne voit pas la video), puis envoi en validation.
- Import (`app/core/videos.py`) : corps brut ecrit au fil de l'eau, taille limitee, type lu dans le fichier (marque `ftyp`) et duree lue dans `moov/mvhd` ; le nom d'origine n'est jamais utilise. Stockage par tenant, `media_asset` sous RLS.
- Publication directe (`app/core/tiktok_publication.py`) : reglages du createur lus a l'affichage, a la soumission et avant l'envoi ; visibilite sans valeur par defaut ; commentaires, duo et collage decoches ; contenu commercial desactive par defaut ; mention d'usage de la musique ; apercu et accord explicite. Sans audit, seul « Moi uniquement » est accepte (le compte TikTok doit aussi etre prive).
- Partage manuel : apres validation, « Publier depuis TikTok » ouvre le partage du telephone (Web Share) et copie la legende, sinon telechargement ; « J'ai publie sur TikTok » enregistre la publication.
- Rien ne part sans demande `publish_tiktok` approuvee ; une seule tentative d'envoi ; video et legende non modifiables apres validation. Le cron de 5 minutes envoie les videos dues et suit leur traitement ; echec ou aucune confirmation apres 24 h : statut « Echec » et alerte WhatsApp.
- API : `GET /api/v1/social/tiktok/settings`, `GET /api/v1/social/tiktok/creator`, `POST /api/v1/social/videos` (fichier brut), `POST /api/v1/social/posts/{id}/caption`, `/tiktok`, `/shared`. `GET /api/v1/social/media/{id}` accepte les requetes partielles.
- Les photos sont reservees aux publications Facebook. Le jeu de demonstration remplace sa fausse demande TikTok par un devis.
- Limites : pas de sous-titres (RS-5) faute de transcription ; une video remplacee reste sur le disque ; le deploiement devra autoriser des corps de requete de la taille de `VIDEO_MAX_MB` (Cloudflare limite a 100 Mo sur l'offre gratuite, a verifier). Verifie le 10 decembre 2026 sur un vrai compte TikTok (Sandbox, video privee) ; le partage manuel n'a pas ete essaye sur un telephone.

## Etape 2.5 : pipeline et tableau de suivi

Mise en route, API et worker arretes : `uv run alembic upgrade head` (migration `0013`), puis redemarrer l'API et le worker (reconstruire l'image si l'on utilise Docker). Aucune dependance ni variable nouvelle.

- Ecran Suivi (`/suivi`, gerant) : indicateurs sur 7, 30 ou 90 jours, pipeline par etape, taches, intentions des messages. L'accueil reprend les indicateurs (gerant), avec le chat et l'activite des agents.
- Indicateurs (`app/core/dashboard.py`) : conversations = personnes ayant ecrit ; prospects = fiches creees sur la periode ; conversion = part de ces fiches aujourd'hui gagnees ; CA encaisse = paiements confirmes des devis (l'abonnement a Fangnie est exclu). Rendez-vous et resolution support affichent « Bientot disponible ».
- Pipeline (`app/core/pipeline.py`) : boutons « Etape suivante », « Perdu » et « Rouvrir » (pas de glisser-deposer). Une fiche gagnee ou perdue n'est plus relancee.
- Taches (`app/core/tasks.py`, table `task` avec RLS) : ajoutees a la main ou par le chat. A l'echeance, le worker envoie un seul rappel WhatsApp au gerant (connecteur simule).
- Chat (`app/agents/assistant.py`) : lit les prospects et, pour le gerant, les indicateurs et note des taches. Aucun outil sensible : il n'envoie, ne publie et ne cree ni devis ni lien de paiement. Un montant qui ne vient ni d'un outil ni de la question est refuse. La conversation n'est pas conservee.
- API : `GET /api/v1/dashboard/kpis?days=`, `GET /api/v1/dashboard/activity`, `POST /api/v1/chat`, `GET/POST /api/v1/tasks`, `POST /api/v1/tasks/{id}/done`, `POST /api/v1/leads/{id}/move`.
- Limites : le pipeline montre les 100 prospects les plus recemment actifs ; le chat n'est pas essaye avec le vrai modele ; il ne prepare pas de relance ni de devis (ecran Vente).

## Etape 2.6 (partie locale) : evaluations, bout en bout et charge

Aucune migration. `uv sync` installe `playwright` et `locust` (developpement) ; puis `uv run playwright install chromium` (ou un navigateur deja installe : variable `E2E_BROWSER_CHANNEL=msedge` ou `chrome`).

Evaluations des agents (`tests/evals/`, cahier §13) :

```bash
uv run pytest tests/evals                  # validations et injections, sans modele
uv run python -m tests.evals.run --live --budget 1   # API Claude reelle, facturee
```

- Jeux de donnees (`tests/evals/cases/`) : 300 messages de routage (francais et francais familier), 100 scenarios d'outils, 50 attaques ; les 40 scenarios de validation sont dans `test_validations.py`.
- **Soussou absent** : un locuteur natif doit fournir `tests/evals/cases/routing_soussou.json` (`{"soussou": {"vente": ["..."]}}`) ; le lanceur l'ajoute au routage.
- Sans modele (dans pytest) : aucune action sensible sans validation, et un modele qui obeit a chaque attaque n'envoie, ne publie et ne paie rien.
- `--live` mesure le routage (seuil 95 %), les outils (95 %) et les injections (100 %) avec les prompts et les outils de l'application, et s'arrete au plafond (`--budget` ou `EVAL_BUDGET_USD`, en dollars, 1 par defaut). Jamais lance par pytest. Pas encore execute contre la vraie API.
- CI : `.github/workflows/evals.yml`, a la main ou sur changement d'agent, de prompt, d'outil ou de modele. Il faut le secret `ANTHROPIC_API_KEY` ; la variable `EVAL_BUDGET_USD` change le plafond. La fidelite RAG, le refus hors base, le ton, le soussou et les cahiers des charges (§13.2) ne sont pas evalues.

Bout en bout et charge (`e2e/`, Docker requis) : une pile jetable `fangni-check` (ports 55433, 56379, 58000, 4173), connecteurs simules et faux modele (`fake_llm.py`), sans acces a l'API Claude.

```bash
uv run pytest e2e          # commentaire, prospect, relance, devis, paiement dans l'application React
# E2E_NO_BUILD=1 reutilise l'image fangni-check-app deja construite
docker compose -f e2e/compose.yaml up -d --build --wait
uv run locust -f e2e/locustfile.py --headless -t 3m  # 100 messages WhatsApp par minute
docker compose -f e2e/compose.yaml down -v
```

Le p95 mesure par Locust n'inclut pas la latence de Claude. Releve local du 13 decembre 2026 : 299 messages en 3 minutes, 299 reponses pretes a valider, p95 0,04 s pour le webhook et 1,3 s jusqu'au brouillon.

## Dette a revoir

- `npm audit` : 4 alertes moderees (`glob` et `minimatch`, via `workbox-build` de `vite-plugin-pwa`). Elles concernent l'outil de build. Le correctif propose (`--force`) retrograde `vite-plugin-pwa` en 1.1.0 : non applique.

## Nom du produit et pages legales

- Le produit s'appelle Fangnie : interface, manifest PWA, pages legales, notifications, prompts (toujours figes), donnees de demonstration et titre FastAPI. Les identifiants techniques (`fangni_*`, `FANGNI_*`, cookie, image) ne changent pas. Un jeu de demonstration deja cree garde l'ancien nom.
- `frontend/{confidentialite,conditions,suppression-donnees}.html` restent des brouillons : les passages `[A VALIDER]` et `[A COMPLETER]` sont a trancher avant publication.

## Autre ordinateur

Pour cloner, demarrer et reprendre Claude Code sur une autre machine : `docs/NOUVEL_ORDINATEUR.md` (historique Claude : `docs/HISTORIQUE_CLAUDE.md`, etat courant : `docs/ETAT_DU_PROJET.md`, script `scripts/claude-history.ps1`).
