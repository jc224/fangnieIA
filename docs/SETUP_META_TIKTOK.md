# Démarches Meta et TikTok

Documentation officielle consultée le 10 décembre 2026. Le tableau des autorisations et leur usage restent dans `docs/PLATFORMS.md`.

Repères : **[V]** vérifié dans la page citée ; **[NV]** non vérifié (page muette, inaccessible ou information non officielle), à contrôler dans le tableau de bord.

## 0. Prérequis communs

1. Un domaine HTTPS public avec un certificat valide ; les certificats autosignés sont refusés par les webhooks Meta [V][wh]. Ci-dessous, `<DOMAINE>` désigne `https://votre-domaine`, valeur de `APP_BASE_URL`.
2. Un site officiel présentant le service, qui ne soit ni une simple page d'accueil provisoire ni une page de connexion, avec les liens vers la politique de confidentialité et les conditions d'utilisation visibles sans ouvrir de menu [V][tt-rev]. Les trois pages légales existent en brouillon (`frontend/*.html`), à compléter ; le site officiel reste à faire.
3. La politique de confidentialité explique comment demander la suppression de ses données [V][del].
4. Les documents légaux de l'entreprise pour sa vérification [NV : la liste est dans le Business Help Center de Meta][biz].

URL à publier (à créer) :

| Page | URL proposée |
|---|---|
| Politique de confidentialité | `<DOMAINE>/confidentialite` |
| Conditions d'utilisation | `<DOMAINE>/conditions` |
| Instructions de suppression des données | `<DOMAINE>/suppression-donnees` |

Ces pages statiques sont lisibles sans connexion en développement et dans le build. En production, Caddy doit servir `<chemin>.html` (`try_files {path} {path}.html /index.html`). Remplacer chaque mention « À COMPLÉTER », retirer la ligne « Brouillon » et les faire relire avant publication.

## 1. Meta (Facebook et Messenger)

### 1.1 Créer l'application

1. Aller sur <https://developers.facebook.com/apps/creation/>, saisir le nom et l'e-mail de contact, choisir les cas d'usage (gestion d'une page, Messenger, Facebook Login) [V][create]. Les libellés exacts des cas d'usage sont à relever à l'écran [NV].
2. Rattacher un portefeuille d'entreprise (Business portfolio) : obligatoire dès que l'application accède à des données que vous ne possédez ni ne gérez [V][create].
3. Réglages de base : nom affiché, e-mail, URL des conditions d'utilisation, icône, catégorie et finalité sont exigés pour passer en mode Live [V][basic]. Renseigner aussi la politique de confidentialité, le domaine et l'URL de suppression des données.
4. Suppression des données : une URL d'instructions suffit, un « callback » n'est pas obligatoire [V][del]. Le code n'a pas de callback : utiliser `<DOMAINE>/suppression-donnees`.

### 1.2 Connexion OAuth

1. URI de redirection valide, à l'identique (mode strict) : `<DOMAINE>/api/v1/social/facebook/callback` [V][sec].
2. Laisser « Require App Secret » désactivé : le code n'envoie pas `appsecret_proof` [V][sec].
3. Facebook Login for Business : créer une configuration de type « User access token » avec les autorisations du §1.3, puis renseigner son identifiant dans `META_LOGIN_CONFIG_ID`. Le code envoie `config_id` et plus `scope`, que Meta déconseille [V][flb]. Si une autorisation demandée n'est pas accordée, aucune ne l'est [V][flb].

### 1.3 Autorisations à demander

`pages_show_list`, `pages_manage_metadata`, `pages_read_engagement`, `pages_read_user_content`, `pages_manage_posts`, `pages_manage_engagement`, `pages_messaging`, `business_management`, `read_insights` (identiques à `SCOPES` dans le code). `read_insights` sert aux statistiques (étape 1.5) : l'ajouter à la configuration puis reconnecter la page.

Points à surveiller :

- `business_management` : la page Messenger la cite parmi les autorisations des conversations [V][msg], alors que la référence des autorisations ne la liste pas comme dépendance [V][perm]. Ajoutée par prudence ; son examen en revue est à prévoir.
- `publish_video` n'est pas demandée : elle concerne les vidéos en direct [V][perm] ; la documentation Pages la cite pour les vidéos, hors du périmètre actuel (texte et photo).

### 1.4 Webhook

1. Produit Webhooks, objet « Page » : URL de rappel `<DOMAINE>/webhooks/meta`, jeton de vérification égal à `META_WEBHOOK_VERIFY_TOKEN`, champs `feed` et `messages` [V][wh-page].
2. Le serveur doit répondre au `hub.challenge`, vérifier `X-Hub-Signature-256` (`META_APP_SECRET`) et renvoyer 200 : c'est fait dans `app/api/webhooks/meta.py` [V][wh].
3. L'abonnement de chaque page (`subscribed_apps`) est fait par le code à la connexion. La personne doit avoir sur la page les droits requis, dont la tâche MESSAGING pour les messages [V][wh-page].
4. Passer l'application en mode Live pour recevoir les notifications réelles [NV pour les pages : exigence explicite dans les documentations Instagram et WhatsApp, et annonce Meta de 2019][live].
5. En développement, le proxy Vite transmet `/api` et `/webhooks` : un tunnel peut viser le port 5173. En production, Caddy doit router `/api` et `/webhooks` sur le même domaine (`docs/ARCHITECTURE.md` §8 ; le Caddyfile n'existe pas encore).

### 1.4 bis Webhook WhatsApp

1. Console Meta, produit WhatsApp, Configuration : URL de rappel `<DOMAINE>/webhooks/meta` (la même que pour les pages) et le même jeton de vérification `META_WEBHOOK_VERIFY_TOKEN`. Les webhooks WhatsApp utilisent le même secret d'application (`META_APP_SECRET`) pour la signature `X-Hub-Signature-256`.
2. Dans « Champs du webhook » du produit WhatsApp, s'abonner au champ `messages` (textes reçus et statuts).
3. Renseigner `WHATSAPP_PHONE_NUMBER_ID` (identifiant du numéro, pas le numéro) et `WHATSAPP_TENANT_SLUG` (slug du tenant qui possède ce numéro).
4. Seuls les textes sont traités ; statuts et autres types sont ignorés. Une réponse n'est possible que dans les 24 h après le dernier message ; au-delà, seuls les modèles approuvés sont envoyés (relances).

### 1.5 Vérification d'entreprise et revue

1. Tant que seules des personnes ayant un rôle sur l'application l'utilisent (l'accès « Standard »), ni revue ni vérification [V][access]. La page Fangnie peut donc être gérée ainsi. La page Messenger confirme qu'aucune revue n'est requise pour n'envoyer et recevoir que les messages de sa propre page [V][msg].
2. Pour les clients externes, accès « Advanced » : vérification d'entreprise obligatoire (Réglages > De base > Vérification) [V][biz] et revue autorisation par autorisation [V][access].
3. Dossier de revue : un enregistrement d'écran pour chaque autorisation, une application accessible aux examinateurs, uniquement les autorisations utilisées [V][review][intro]. Délai habituel de moins d'une semaine [V][intro]. [NV] : nombre d'appels d'API préalables exigé.
4. Les écrans de publication, de réponse aux commentaires et Messenger n'existent pas encore (étapes 1.2 à 1.5) : la revue ne peut pas être demandée pour ces autorisations avant.
5. Basculer en mode Live une fois la revue obtenue [V][modes].

Version de l'API : v27.0 (4 novembre 2026), conforme à `META_GRAPH_VERSION` [V][changelog].

## 2. TikTok

**Risque à lever avant de commencer** : les règles TikTok refusent les outils internes ou privés (par exemple publier sur ses propres comptes) et les applications en test [V][tt-share][tt-rev]. Le dossier doit présenter Fangnie comme un service ouvert à de nombreuses PME, avec un site public fonctionnel. Un usage limité à la seule page Fangnie risque d'être refusé.

### 2.1 Créer l'application

1. Créer un compte développeur, de préférence une organisation, puis « Manage apps » > « Connect an app » [V][tt-app].
2. Renseigner l'icône (1024 x 1024, 5 Mo au plus), le nom (sans référence à un réseau social), la catégorie, la description, la plateforme « Web » et l'URL du site [V][tt-app][tt-rev].
3. URL des conditions, de la politique de confidentialité et du site : à vérifier dans « URL properties » (domaine, ou préfixe d'URL avec un fichier de signature à publier) [V][tt-app].
4. Ajouter les produits « Login Kit » et « Content Posting API » avec l'option « Direct Post » [V][tt-post].

### 2.2 Redirection, scopes, webhook

- URI de redirection : `<DOMAINE>/api/v1/social/tiktok/callback` ; HTTPS, sans paramètre ni fragment, 512 caractères au plus [V][tt-login].
- Scopes : `user.info.basic` et `video.publish`, identiques à `app/connectors/tiktok.py`.
- Webhook : aucun. Le code n'a pas de route `/webhooks/tiktok` : ne pas en déclarer. Le worker interroge l'état des publications.

### 2.3 Tester en sandbox

Depuis la fiche de l'application, basculer sur « Sandbox » et ajouter jusqu'à 10 comptes cibles (5 sandboxes au plus). La sandbox ne permet pas de publication publique [V][tt-sand].

### 2.4 Revue de l'application, puis audit

1. Revue : expliquer chaque produit et scope, joindre une à cinq vidéos (50 Mo chacune) montrant le parcours complet sur le domaine déclaré [V][tt-app][tt-rev].
2. Sans audit : 5 utilisateurs au plus par 24 h, compte en privé au moment de publier, visibilité `SELF_ONLY` uniquement [V][tt-share].
3. Audit (formulaire lié depuis les règles de partage) pour lever la restriction [V][tt-share][tt-post]. [NV] : délai.
4. L'audit exige une interface précise [V][tt-share] : pseudo du créateur et réglages lus à chaque publication, visibilité choisie sans valeur par défaut, commentaires, duo et stitch décochés, mention d'usage musical, contenu commercial désactivé par défaut, aperçu et consentement explicite. L'étape 1.3 l'intègre (écran `/reseaux/video`) ; une fois l'audit obtenu, passer `TIKTOK_AUDITED=true`.

## 3. Ordre conseillé

1. Mettre en ligne le domaine HTTPS, le site et les trois pages légales.
2. Créer les deux applications et vérifier les URL.
3. Tester la connexion avec des comptes ayant un rôle (Meta) ou en sandbox (TikTok), avec `CONNECTORS_MODE=live`.
4. Lancer la vérification d'entreprise Meta sans attendre.
5. Après les étapes 1.2 à 1.5 : revue Meta, revue puis audit TikTok.

## Incohérences relevées

| Sujet | Constat |
|---|---|
| Interface TikTok | Exigences de l'audit non détaillées dans le plan ; intégrées à l'étape 1.3 |

Les URL de redirection et de webhook ainsi que les listes d'autorisations de `docs/PLATFORMS.md` correspondent au code.

[create]: https://developers.facebook.com/docs/development/create-an-app/
[basic]: https://developers.facebook.com/docs/development/create-an-app/app-dashboard/basic-settings
[del]: https://developers.facebook.com/docs/development/create-an-app/app-dashboard/data-deletion-callback
[sec]: https://developers.facebook.com/docs/facebook-login/security/
[flb]: https://developers.facebook.com/docs/facebook-login/facebook-login-for-business/
[perm]: https://developers.facebook.com/docs/permissions/
[msg]: https://developers.facebook.com/docs/messenger-platform/overview
[wh]: https://developers.facebook.com/docs/graph-api/webhooks/getting-started
[wh-page]: https://developers.facebook.com/docs/graph-api/webhooks/getting-started/webhooks-for-pages/
[live]: https://developers.facebook.com/blog/post/2019/09/23/live-mode-for-production-use/
[access]: https://developers.facebook.com/docs/graph-api/overview/access-levels/
[biz]: https://developers.facebook.com/docs/development/release/business-verification
[review]: https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/app-review
[intro]: https://developers.facebook.com/docs/app-review/introduction
[modes]: https://developers.facebook.com/docs/development/build-and-test/app-modes
[changelog]: https://developers.facebook.com/docs/graph-api/changelog
[tt-app]: https://developers.tiktok.com/doc/getting-started-create-an-app
[tt-login]: https://developers.tiktok.com/doc/login-kit-web
[tt-post]: https://developers.tiktok.com/doc/content-posting-api-get-started
[tt-share]: https://developers.tiktok.com/doc/content-sharing-guidelines
[tt-rev]: https://developers.tiktok.com/doc/app-review-guidelines
[tt-sand]: https://developers.tiktok.com/docs/en/add-a-sandbox
