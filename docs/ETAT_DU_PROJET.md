# Etat du projet Fangnie (au 18 decembre 2026)

Document pour reprendre sans historique de conversation. Lire aussi `CLAUDE.md`, `docs/PLAN.md` et `README.md` (une section par etape). Aucun secret ici.

## Regles de travail de l'utilisateur

- Deleguer a des sous-agents, ne pas faire le travail seul ; modele Sonnet pour le simple, Opus avec parcimonie.
- Contexte minimal pour chaque sous-agent ; resumer chaque resultat en 3 lignes.
- Demander l'accord de l'utilisateur avant de passer a l'etape suivante.
- Jamais d'action reelle (publication, message, paiement, envoi) sans validation explicite.
- Peu de commentaires dans le code, pas d'emojis, code sobre sans rien d'inutilise, chaque etape documentee dans le README.
- Ne pas commiter ni pousser sans demande ; ne jamais afficher `.env` ni un secret.

## Avancement du plan

Cochees dans `docs/PLAN.md` : 0.1 a 0.5, 1.1, 1.2, 1.3, 2.1, 2.2.

Non cochees dans le plan (verifier le README, qui documente 0.6, 1.4, 1.5, 2.3, 2.4 et 2.5 comme codees) :

- 0.6 Connexion Facebook et TikTok : code present, case non cochee.
- 1.4 Commentaires et Messenger ; 1.5 Prospects et statistiques ; 2.3 Catalogue et devis PDF ; 2.4 Paiement Djomy (Fake tant que la documentation manque, `TODO(djomy-doc)`).
- 2.5 Pipeline et suivi : faite, non cochee, en attente du test de l'utilisateur.
- 2.6 Evaluations, bout en bout, mise en service : partie locale faite (evaluations `tests/evals/`, `e2e/`, charge Locust), non commitee a la date de ce document ; evaluations reelles contre l'API Claude non lancees ; jeu soussou a fournir par un locuteur natif (`tests/evals/cases/routing_soussou.json`). Deploiement, Sentry et 2e tenant restent a faire.

## Comptes connectes

- Facebook : page Fangni connectee. Il restait a ajouter la permission `read_insights` a la configuration Meta puis a reconnecter la page.
- TikTok : compte `fangnieia` en Sandbox.
- WhatsApp : le numero professionnel reel de l'utilisateur est en attente d'examen chez Meta ; le numero de test Meta est en service. Reception des messages par le webhook Meta (`/webhooks/meta`) codee.

## Points ouverts

- Modeles WhatsApp a faire approuver : `fangnie_code_connexion`, `fangnie_relance_d1`, `fangnie_relance_d3`, `fangnie_relance_d7`.
- VPS hosting.com a commander (Linux XS, Ubuntu 24.04, Londres), cible `app.fangnie.store`. Le compte cPanel mutualise est inutilisable (pas de Docker) : ne rien y toucher. Le Caddyfile et le compose de production n'existent pas encore (`docs/ARCHITECTURE.md` §8).
- Sentry (`SENTRY_DSN`) et creation du 2e tenant (pilote).
- Pages legales (`frontend/confidentialite.html`, `conditions.html`, `suppression-donnees.html`) : brouillons, passages `[A VALIDER]` et `[A COMPLETER]` a trancher avant publication ; renommer les applications Meta et TikTok ; publier l'application Meta (sinon pas de webhooks reels).
- `META_WEBHOOK_VERIFY_TOKEN` : a changer (valeur de depart a ne pas garder en production).
- Dette : alertes `npm audit` (outil de build, voir README).
- Depot : une entree `fangnieIA` (dossier avec son propre `.git`) est suivie par git par erreur ; a retirer apres accord.

## Memoire Claude

Le dossier `memory/` de l'historique (voir `docs/HISTORIQUE_CLAUDE.md`) contient notamment la note sur l'hebergement. Sur un nouvel ordinateur sans historique, ce document la remplace.
