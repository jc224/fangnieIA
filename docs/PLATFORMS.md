# Plateformes : autorisations et démarches

Documentation officielle consultée le 9 décembre 2026. Les liens sont repris en tête de `app/connectors/meta.py` et `app/connectors/tiktok.py`.

## Facebook (Graph API v27.0)

| Autorisation | Usage dans Fangnie | Étape |
|---|---|---|
| `pages_show_list` | Lister les pages gérées par la personne qui se connecte | 0.6 |
| `pages_manage_metadata` | Abonner l'application aux webhooks de la page | 0.6 |
| `pages_read_engagement` | Lire les publications et les statistiques de la page | 1.5 |
| `pages_read_user_content` | Lire les commentaires reçus | 1.4 |
| `pages_manage_posts` | Publier et programmer après validation | 1.2 |
| `pages_manage_engagement` | Répondre aux commentaires ou les masquer après validation | 1.4 |
| `pages_messaging` | Répondre sur Messenger après validation, dans les 24 h | 1.4 |
| `business_management` | Citée par la documentation Messenger pour les conversations | 1.4 |
| `read_insights` | Portée, vues et clics des publications de la page | 1.5 |

Champs de webhook de la page : `feed`, `messages`. L'option « Require App Secret » ne doit pas être activée (`appsecret_proof` n'est pas envoyé).

Checklist de la revue Meta :

- [ ] Application Meta de type Business créée ; produits Facebook Login for Business, Webhooks et Messenger ajoutés.
- [ ] Configuration « User access token » avec les autorisations ci-dessus ; son identifiant dans `META_LOGIN_CONFIG_ID`.
- [ ] URI de redirection : `<APP_BASE_URL>/api/v1/social/facebook/callback`.
- [ ] Webhook de la page : `<domaine>/webhooks/meta`, jeton `META_WEBHOOK_VERIFY_TOKEN`, champs `feed` et `messages`.
- [ ] Politique de confidentialité et URL de suppression des données publiées.
- [ ] Vérification de l'entreprise.
- [ ] Vidéo de démonstration et justification de chaque autorisation.
- [ ] Demande de revue envoyée.

## TikTok (API v2)

| Autorisation | Usage dans Fangnie | Étape |
|---|---|---|
| `user.info.basic` | Identifier le compte et afficher son nom | 0.6 |
| `video.publish` | Publier une vidéo après validation | 1.3 |

Tant que l'audit n'est pas passé : publications privées (`SELF_ONLY`), compte réglé sur privé au moment de publier, 5 utilisateurs au plus par 24 h.

Checklist :

- [ ] Application TikTok créée ; produits Login Kit et Content Posting API ajoutés.
- [ ] URI de redirection en HTTPS, sans paramètre : `<APP_BASE_URL>/api/v1/social/tiktok/callback`.
- [ ] Domaine vérifié.
- [ ] Autorisation `video.publish` demandée.
- [ ] Demande d'audit Content Posting API envoyée.

## Connecter les vrais comptes

Démarches détaillées et points à vérifier : `docs/SETUP_META_TIKTOK.md`.

La connexion réelle exige `CONNECTORS_MODE=live`, les identifiants ci-dessus et `TOKEN_ENC_KEY`. TikTok refuse les URI en `http` : il faut un domaine HTTPS (déploiement ou tunnel). L'envoi des codes de connexion par WhatsApp n'a pas encore de version réelle : en mode `live`, se connecter d'abord à Fangnie en mode `fake`, puis redémarrer l'API en `live` (la session reste valable 12 h).
