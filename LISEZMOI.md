# Dossier à donner à Claude Code — FANGNI AI

## Contenu
- `CLAUDE.md` : règles permanentes du projet (backend Python/FastAPI, front React/TypeScript, PostgreSQL, structure, conventions, interdits). À la racine du dépôt.
- `docs/CAHIER_DES_CHARGES.md` : cahier des charges v0.1 (source de vérité fonctionnelle).
- `docs/ARCHITECTURE.md` : structure du code, schéma PostgreSQL, RLS, flux, couche LLM, déploiement.
- `docs/PLAN.md` : 17 étapes ordonnées (fondations, module Réseaux sociaux, module Vente, puis V1) avec critères de fin.
- `docs/ui-reference/simulation.html` : la simulation validée, template de l'interface.

## Comment l'utiliser
1. Créer un dépôt GitHub vide (ex. `fangni-ai`) et y copier tout ce dossier tel quel.
2. Ouvrir Claude Code dans ce dépôt.
3. Premier message à envoyer :

> Lis CLAUDE.md, docs/CAHIER_DES_CHARGES.md, docs/ARCHITECTURE.md et docs/PLAN.md, puis ouvre docs/ui-reference/simulation.html. Réalise uniquement l'étape 0.1 du plan : propose d'abord ton plan de fichiers, puis code, teste, et montre-moi le critère de fin. Ne passe pas à l'étape suivante sans mon accord.

4. Ensuite, une étape par session ou par demande : « Réalise l'étape 0.2 du plan. »
5. Après chaque étape, vérifier le critère de fin et cocher la case dans `docs/PLAN.md`.
