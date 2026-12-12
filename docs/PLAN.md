# Plan d'implémentation — Fangnie

Ce plan découpe le cahier des charges (§14, planning S0–S6) en étapes que Claude Code réalise **une par une, dans l'ordre**. Chaque étape se termine par un critère vérifiable, des tests verts et un commit. Ne pas commencer une étape avant que la précédente soit terminée et validée par Ygf.

Les identifiants entre crochets renvoient aux exigences du cahier des charges (`docs/CAHIER_DES_CHARGES.md`).

**Comment travailler sur une étape (consigne pour Claude Code)**
1. Relire l'étape, les exigences citées du cahier des charges et les écrans correspondants de `docs/ui-reference/simulation.html`.
2. Proposer un court plan (fichiers créés ou modifiés, migrations, tests) avant d'écrire le code.
3. Coder le backend puis le front (régénérer `schema.ts` entre les deux), écrire les tests, lancer `pytest`, `ruff`, `mypy`, puis `npm run lint`, `npm run typecheck`, `npm test`.
4. Montrer le critère de fin (commande, capture ou scénario) et cocher la case ci-dessous.

---

## Phase 0 — Fondations (S0–S1, du 10 au 18 décembre)

### Étape 0.1 — Squelette du projet
- Backend : `pyproject.toml` (uv), structure de `docs/ARCHITECTURE.md` §2, `config.py`, `main.py`, route `/api/v1/health`.
- Front : `frontend/` créé avec Vite (modèle `react-ts`), React Router, TanStack Query, `openapi-fetch` + `openapi-typescript` (script `gen:api`), eslint, prettier, vitest ; proxy Vite `/api` → `localhost:8000`.
- `compose.yaml` (Postgres pgvector + Redis), `Dockerfile`, `.env.example`, `ruff`, `mypy`, `pytest`.
- GitHub Actions : deux jobs (backend : ruff, mypy, pytest ; front : lint, typecheck, vitest, build) sur chaque push.
- **Critère de fin** : `/api/v1/health` répond `200` ; `npm run dev` affiche une page React qui appelle `/api/v1/health` via le client typé ; CI verte.
- [x] Terminé (tests, front et Docker vérifiés ; CI GitHub non vérifiée, faute de dépôt)

### Étape 0.2 — Base, migrations et RLS
- `db.py` (moteur async, `tenant_session`, `platform_session`), `models/base.py`, Alembic.
- Rôles `fangni_owner`, `fangni_app`, `fangni_platform` créés par un script SQL d'initialisation.
- Tables `event`, `approval_request`, `agent_run`, `tool_call`, `llm_call`, `usage_cost` avec RLS ; tables globales sans RLS `tenant`, `app_user`, `membership`, `login_code`, `webhook_event` (ARCHITECTURE §3–4).
- `webhook_event` inaccessible à `fangni_app`, réservée à `fangni_platform` ; effacement du `payload` après 7 jours (`core/webhooks.py`, cron quotidien dans `worker.py`).
- Test d'isolation automatique (découverte des tables RLS) [§5 Sécurité, §11.1].
- **Critère de fin** : `alembic upgrade head` sur base vide ; test d'accès croisé A/B vert ; une table sans politique fait échouer le test.
- [x] Terminé

### Étape 0.3 — Interface React de base (template de la simulation)
- Extraire le CSS de la simulation vers `frontend/src/styles/app.css`, polices Sora/Inter auto-hébergées dans `frontend/public/fonts/`.
- `layout/Shell.tsx` : barre latérale et navigation de la simulation (Orchestrateur, Réseaux sociaux, Vente, Rendez-vous, Cahier des charges, Support, Suivi, Assistant vocal ; Pilotage : Validations, Modèles IA, Abonnement), version mobile en navigation horizontale ; une route React Router par entrée.
- Composants partagés repris de la simulation : `Panel`, `Kpi`, `Pill`, `Badge`, `Toast`, `DataTable`, `EmptyState` ; bascule clair/sombre ; `vite-plugin-pwa` (manifest, icônes, cache de l'application).
- Écrans non développés : composant `ComingSoon` dans le même style.
- Tests vitest des composants partagés.
- **Critère de fin** : rendu visuellement identique à la simulation sur ordinateur et sur téléphone (comparaison côte à côte) ; page d'accueil < 300 Ko compressés.
- [x] Terminé

### Étape 0.4 — Authentification et équipe [AD-1, AD-2]
- Connexion par numéro de téléphone + code à usage unique (OTP) envoyé par WhatsApp ; en `CONNECTORS_MODE=fake`, le code est écrit dans les journaux.
- API : `POST /api/v1/auth/request-code`, `POST /api/v1/auth/verify`, `GET /api/v1/me`, `POST /api/v1/auth/logout` ; cookie de session `HttpOnly` + en-tête CSRF (ARCHITECTURE §6 bis) ; rôles `owner` / `member` ; drapeau `is_superadmin`.
- Front : page `Login` (téléphone puis code), garde de routes, menu adapté au rôle.
- Script `seed` : tenant « JeunesCodeurs », utilisateur Ygf, données de démo proches de la simulation.
- Limitation de débit sur l'envoi de codes (5 par heure par numéro).
- **Critère de fin** : connexion de bout en bout en mode fake ; un membre ne voit pas les écrans réservés au propriétaire ; tests verts.
- Reporté (non réalisé à cette étape) : gestion d'équipe à l'écran (AD-2 : inviter, retirer, changer un rôle, droits par agent) et alerte de nouvelle connexion.
- [x] Terminé

### Étape 0.5 — Noyau : journal, couche LLM, coûts, validations [HV-1, HV-2, HV-3, AD-4, §12]
- `core/events.py`, `core/llm.py` (ARCHITECTURE §6), `core/costs.py`, `core/approvals.py` avec registre d'exécuteurs.
- API `/api/v1/approvals` (liste, détail, approuver, modifier, refuser) et écran React **Validations** (comme la simulation : liste en attente, Valider / Modifier / Refuser, historique) ; badge du nombre en attente rafraîchi toutes les 30 s.
- Notification WhatsApp au gérant avec lien signé vers la demande ; expiration 24 h (cron).
- Écran React super-admin « Coûts » (`/admin`) : coût du jour et du mois par tenant, par agent, par modèle ; alerte à 80 %.
- Worker ARQ (`worker.py`, créé à l'étape 0.2 pour la purge) : ajouter une tâche de test et les tâches de validation.
- **Critère de fin** : une `approval_request` factice est validée depuis l'écran, exécutée par le worker et tracée dans `event` ; un appel LLM réel (clé de test) apparaît dans `llm_call` avec son coût ; le plafond à 100 % force Haiku et à 120 % bloque l'appel (tests unitaires).
- [x] Terminé

### Étape 0.6 — Connexion Facebook et TikTok [RS-1]
- `connectors/meta.py` et `connectors/tiktok.py` (réels + fakes), OAuth Facebook (jeton de page) et TikTok, jetons chiffrés, statut visible dans **Réseaux sociaux > Comptes**.
- Webhooks Meta : vérification (`hub.challenge`) et signature `X-Hub-Signature-256`.
- Liste des autorisations demandées et checklist des démarches (revue Meta, audit TikTok) dans `docs/PLATFORMS.md`.
- **Critère de fin** (= jalon S1 du cahier) : la page Fangnie et le compte TikTok sont connectés ; test d'isolation des tenants vert.
- [ ] Terminé

---

## Phase 1 — Module 1 : agent Réseaux sociaux (S2–S3, jusqu'au 1er janvier)

### Étape 1.1 — Profil, objectifs et calendrier éditorial [RS-2]
- Écran de réglages : activité, ton, objectifs, offre à promouvoir, horaires, sujets interdits (`tenant.business_profile`).
- Outils `proposer_calendrier` et `rediger_publication` (Haiku ; Sonnet seulement si demandé) : 8 propositions par semaine avec thème, texte FR, version soussou (marquée « à relire »), hashtags, idée de visuel ou de vidéo, date et heure.
- Cron hebdomadaire (dimanche 18 h) + bouton « Générer la semaine ».
- Écran **Réseaux sociaux** comme la simulation : calendrier de la semaine, formulaire « Nouvelle publication » (réseau, thème, ton, génération), commentaires classés, statistiques.
- **Critère de fin** : une semaine de 8 brouillons générée en < 60 s, coût tracé < 0,05 $.
- [x] Terminé

### Étape 1.2 — Validation et publication Facebook [RS-3, RS-4]
- Chaque publication passe par `approval_request` (`publish_facebook`) ; modification possible avant validation.
- Exécuteur : publication immédiate ou programmée via l'API Pages ; photos depuis `media_asset`.
- Cron toutes les 5 minutes : contrôle des publications dues et des échecs ; alerte au gérant en cas d'échec.
- **Critère de fin** (= jalon S2) : une semaine de publications Fangnie validée et programmée sur la vraie page Facebook.
- [x] Terminé

### Étape 1.3 — TikTok et vidéos [RS-4, RS-5]
- Import d'une vidéo depuis le téléphone (formulaire mobile, taille max configurable), légende et hashtags proposés.
- Exécuteur `publish_tiktok` : interrogation des réglages du créateur, envoi via Content Posting API ; tant que l'audit n'est pas passé, mode privé **ou** lien de partage manuel (bouton « Publier depuis TikTok »).
- **Critère de fin** : une vidéo validée est envoyée sur le compte TikTok (privé accepté) ou partagée manuellement en un geste.
- [x] Terminé

### Étape 1.4 — Commentaires et Messenger [RS-6, OR-1, OR-2]
- Webhooks commentaires et messages → `social_interaction`.
- Orchestrateur v1 (`agents/orchestrator.py`) : pré-filtre, classification Haiku (intention, urgence, confiance), confiance < 0,6 → humain.
- Brouillon de réponse par l'agent ; validation (`reply_comment`, `reply_message`, `hide_comment`) ; respect de la fenêtre Messenger de 24 h ; réclamations et urgences marquées en rouge et transférées.
- **Critère de fin** (= jalon 1 du cahier, fin S3) : chaque commentaire reçu sur la page Fangnie reçoit une réponse proposée en < 15 min ; aucune réponse publiée sans validation (test sur 40 scénarios sensibles).
- [ ] Terminé

### Étape 1.5 — Prospects issus des réseaux et statistiques [RS-7, RS-8]
- Outil `creer_prospect` : un commentaire ou message d'intérêt (prix, démo, « comment ça marche ») crée `contact` + `lead` (source, lien vers l'interaction) et propose une conversation privée (validée).
- Cron quotidien de collecte des statistiques (`post_metric`) ; tableau par publication, top 3 / flop 3 de la semaine.
- **Critère de fin** : un commentaire « c'est combien ? » de test crée une fiche prospect visible dans **Vente** ; le tableau de statistiques affiche les données réelles de la page.
- [ ] Terminé

> Si une semaine glisse (fêtes de fin d'année), les réponses Messenger automatiques et le tableau de statistiques passent en V1 sans décaler le jalon (cahier §14, marge).

---

## Phase 2 — Module 2 : agent Vente (S4–S6, jusqu'au 22 janvier)

### Étape 2.1 — Fiches prospects et qualification [VE-1]
- Écran **Vente** comme la simulation : liste des prospects, fiche détaillée (besoin, budget, délai, décideur, source, dernière activité), score.
- Score par règles (MVP) inspiré de la simulation : interactions, budget connu, délai connu, poids de la source ; température chaud/tiède/froid.
- Conversation Messenger et WhatsApp avec l'agent Vente (Haiku) : questions de qualification BANT simplifiées, mise à jour de la fiche via `maj_qualification`.
- **Critère de fin** : un prospect venu d'un commentaire Facebook est qualifié par conversation et sa fiche est complète.
- [x] Terminé

### Étape 2.2 — Relances planifiées [VE-3, CU2]
- `follow_up` J+1, J+3, J+7 créées automatiquement ; chaque relance passe en validation (première relance obligatoire en MVP) ; respect de la fenêtre WhatsApp 24 h (modèle approuvé sinon) ; arrêt si réponse ou STOP.
- **Critère de fin** (= jalon S4) : un prospect est relancé après validation ; une réponse du prospect annule les relances suivantes (test).
- [x] Terminé

### Étape 2.3 — Catalogue et devis PDF [VE-2]
- Écran catalogue (ajout, import CSV), outils `chercher_produit`, `obtenir_prix`, `generer_devis` : prix **uniquement** du catalogue, numérotation unique, PDF WeasyPrint aux couleurs du tenant.
- Envoi du devis après validation (`send_quote`).
- Post-traitement : toute réponse de l'agent contenant un montant absent du catalogue ou du devis est bloquée et transférée.
- **Critère de fin** : devis PDF généré et validé ; test « prix inventé » bloqué.
- [ ] Terminé

### Étape 2.4 — Paiement Djomy [VE-4, AD-3]
- `connectors/djomy.py` selon la documentation Djomy (sandbox) ; tant qu'elle n'est pas disponible, `FakeDjomy` + `TODO(djomy-doc)`.
- Lien de paiement après validation ; webhook signé + vérification de statut ; idempotence ; reçu au client.
- Écran **Abonnement** comme la simulation (offre Pro 350 000 GNF, paiement Orange Money / MTN MoMo / PayCard, factures).
- **Critère de fin** (= jalon S5) : un devis validé est payé en sandbox Djomy (ou fake si la sandbox n'est pas ouverte) et passe à « payé » en < 1 min.
- [ ] Terminé

### Étape 2.5 — Pipeline et tableau de suivi minimal [SV-1, SV-2, SV-3]
- Kanban par étape (glisser-déposer avec `@dnd-kit/core`, ou boutons « étape suivante » si plus simple), tâches, 6 KPI (conversations, prospects, conversion, CA encaissé, rendez-vous, résolution support) filtrables 7/30/90 jours ; écran **Suivi** et accueil **Orchestrateur** (KPI + activité des agents + chat) comme la simulation.
- **Critère de fin** : les KPI de l'accueil correspondent aux données en base (test de calcul).
- [ ] Terminé

### Étape 2.6 — Évaluations, bout en bout et mise en service [§13]
- `tests/evals/` : routage (300 messages FR, FR familier, soussou), appels d'outils (100 scénarios), respect des validations (40 scénarios), injections de prompt (50 attaques). Exécution dans la CI sur changement de prompt ou d'outil (job séparé, avec la vraie API, budget plafonné).
- Tests de bout en bout Playwright (`e2e/`, sur l'application React complète avec connecteurs fake) : commentaire → prospect → relance → devis → paiement.
- Test de charge Locust : 100 messages/minute, p95 < 6 s.
- Déploiement production (ARCHITECTURE §8 : images `api` et `caddy` avec le build React), sauvegardes, Sentry (backend et front) ; création du 2e tenant (collaborateur pilote).
- **Critère de fin** (= jalon 2 du cahier, fin S6) : seuils de la section 13 atteints, 2 pilotes actifs.
- [ ] Terminé

---

## Phase 3 — V1 (après le MVP, dans cet ordre)

Chaque module suit le même gabarit : modèles + migration RLS, connecteur (réel + fake), outils, prompt, routes `/api/v1`, régénération de `schema.ts`, page React reprise de la simulation, tests et évaluations.

| Étape | Module | Exigences | Points clés |
|---|---|---|---|
| 3.1 | Assistant vocal (test de faisabilité soussou mené dès S4–S6) | §14 | Notes vocales WhatsApp ; transcription et synthèse soussou à évaluer (ex. modèles ouverts MMS, à vérifier) ; écran **Assistant vocal** de la simulation |
| 3.2 | Agent Rendez-vous | RV-1 à RV-4 | Google Calendar (freeBusy, events), verrou transactionnel sur le créneau (test de concurrence), rappels J−1 / H−2 |
| 3.3 | Agent Support RAG | SU-1 à SU-3 | pgvector, `kb_chunk` vector(384), embeddings `multilingual-e5-small` en local, filtre `tenant_id` dans chaque requête, seuil de pertinence → « je transmets à l'équipe » |
| 3.4 | Agent Cahier des charges | CC-1 à CC-4 | Entretien guidé (Haiku), rédaction par section (Sonnet), export PDF et DOCX, régénération d'une section |
| 3.5 | Résumé hebdomadaire | SV-4 | API Batch, WhatsApp le lundi 8 h |
| 3.6 | Écran Modèles IA et premier ML | RS-9, VE-5, §9 | Tables `prediction`, `model_version` ; mode ombre ; mise en production validée par le super-admin |

---

## Récapitulatif des jalons

| Date | Jalon | Étapes |
|---|---|---|
| Ven. 18 déc. 2026 | Comptes Fangnie connectés, isolation verte | 0.1 → 0.6 |
| Ven. 25 déc. 2026 | Semaine de publications programmée sur Facebook | 1.1 → 1.2 |
| Ven. 1er janv. 2027 | **Jalon 1** : page Fangnie gérée par l'IA | 1.3 → 1.5 |
| Ven. 8 janv. 2027 | Prospect qualifié et relancé | 2.1 → 2.2 |
| Ven. 15 janv. 2027 | Devis payé en sandbox | 2.3 → 2.4 |
| Ven. 22 janv. 2027 | **Jalon 2** : 2 pilotes actifs | 2.5 → 2.6 |
