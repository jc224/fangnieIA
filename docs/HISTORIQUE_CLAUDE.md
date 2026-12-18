# Reprendre l'historique Claude Code sur un autre ordinateur

## Ou est stocke l'historique

Verifie sur la machine d'origine (Windows) en lecture seule :

- `~/.claude/projects/<chemin du projet>/` contient un fichier `<id de session>.jsonl` par conversation, un dossier `<id de session>/` (sous-agents, resultats d'outils) et un dossier `memory/` (fichiers `MEMORY.md` et notes).
- Le nom du dossier est le chemin absolu du projet avec chaque caractere non alphanumerique remplace par `-`. Exemple verifie : `c:\Users\Bangaly\Documents\jeunes codeurs\fangnieIA` donne `c--Users-Bangaly-Documents-jeunes-codeurs-fangnieIA` (le `:`, les `\`, les espaces et les tirets sont verifies ; les points et caracteres accentues ne l'ont pas ete).
- Le dossier depend donc du chemin du projet sur chaque machine. Si le chemin differe, il faut renommer le dossier copie en fonction du nouveau chemin : le script le fait.

## Procedure

Sur l'ancien ordinateur (fermer Claude Code avant) :

```powershell
.\scripts\claude-history.ps1 -Action Export -Zip D:\claude-history.zip
```

Sur le nouveau, apres le clone (`docs/NOUVEL_ORDINATEUR.md`) et depuis la racine du depot :

```powershell
.\scripts\claude-history.ps1 -Action Import -Zip D:\claude-history.zip
```

L'import calcule le nom du dossier d'apres le chemin du depot et refuse d'ecraser un dossier existant ; `-Force` le renomme d'abord en `.bak-<date>`. Le script a ete teste sur des dossiers temporaires (export, import vers un autre chemin, refus sans `-Force`, sauvegarde avec `-Force`).

Puis ouvrir le projet dans Claude Code et lancer `claude --resume` (choisir la conversation) ou `claude --continue` (derniere conversation du dossier). Ces deux options sont connues de Claude Code ; elles n'ont pas pu etre executees ici (commande `claude` absente du terminal de cette session), le comportement exact est donc non verifie dans ce guide. Si la liste est vide, le nom du dossier d'historique ne correspond pas au chemin du projet.

Avec les souvenirs du dossier `memory/` et `docs/ETAT_DU_PROJET.md`, Claude peut aussi reprendre sans les conversations.

## Securite

Les `.jsonl` contiennent tout ce qui a ete affiche pendant les sessions, donc potentiellement des secrets (cles API, jetons, contenu de `.env`). Ne jamais les commiter (le `.gitignore` bloque `*.jsonl` et `claude-history*.zip`), ne jamais les mettre dans un cloud public ou une messagerie. Transfert par cle USB ou canal prive, et supprimer le zip apres l'import.
