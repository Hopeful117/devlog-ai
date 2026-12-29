# Répétition de la mise à jour vers V117 et ops-43

Étape de publication des Stories [0323](../stories/0323-add-a-project-from-claude/story.md) et
[0324](../stories/0324-safe-interrupted-updates/story.md), faite le 2026-12-29 avec l'accord du propriétaire. **Réussie sur
une copie jetable.** L'installation conservée n'a pas changé : elle est toujours en V116 avec ops-42.

## Ce qui est publié

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.52557019231`, source `2a442ebe` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52557019231)) |
| Candidate | `229b61f5ac166c2a4f88ecabfe95ec14929a94461d2ec1980a5a7429c259dc4f` |
| Manifeste de version | `83be6fc523bf594b4491845e81bab8534be84a3f82e84631d086bf53dae7babc` |
| Gestionnaire | ops-43, `a9de8bc275796ab7a29f757e55020a0daf47020531bccde224a4b9412d214314` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52562562557)) |
| Archive ops-43 | `d4101461b47c68e6100608f2c3e22ed5948fb4bee2ad2a0b3d47e8b5b8c579bf` |
| Schéma | V116 vers V117 |

## Mise à jour de la copie, avec des pannes provoquées

Les étapes se suivent sur la même installation, partie de V116 et d'ops-42 publiés.

| Étape | Résultat |
|---|---|
| Installation d'ops-43 par ops-42 | Réussie, succession enregistrée |
| Téléchargement d'image en échec | Refus en 31 s ; aucun conteneur arrêté, enregistrement inchangé |
| Panne après la sauvegarde | Mise à jour refusée ; l'ancienne version est de nouveau saine |
| Processus tué pendant la sauvegarde | Les services restent arrêtés ; la mise à jour suivante est refusée et nomme `abandon-update` |
| `reconcile`, puis `abandon-update` | L'ancienne version est saine après 38 s, empreinte des migrations vérifiée |
| Mise à jour suivante | Réussie en 79 s, cinq services sains, schéma V117, aucun appel à un registre après l'arrêt |
| Données synthétiques | Conservées ; seule table nouvelle : `project_agent_access`, vide |
| Sauvegarde V116 restaurée à part | `VERIFIED_ISOLATED_RESTORE` en 36 s |

Ces essais couvrent le critère 8 de la Story 0324.

## Ajout de projets sur la copie mise à jour

Les images et le serveur MCP sont ceux qui sont publiés.

| Essai | Résultat |
|---|---|
| Claude : dialogue refusé | Rien ne change |
| Claude : dialogue accepté | Projet créé, ouvert à Claude et suivi ; le propriétaire est celui des projets existants |
| Shell : `projects add`, après saisie du slug | Projet créé, ouvert à Claude et suivi |
| Dépôt injoignable (proxy de l'essai coupé) | Refus par les deux voies, rien n'est créé |
| Premier import | Commence seul, moins de cinq minutes et demie après l'ajout |
| Contenu importé | 1 523 commits et 304 Stories pour DevLog ; 61 commits pour l'autre dépôt |
| `projects agent close`, puis `open` | Claude voit l'accès retiré ; la commande inverse le rend |
| Journal de Core | Aucune erreur |

La suppression d'un projet ajouté et le refus lorsque le réglage est désactivé avaient été essayés avant la fusion (PR 509).

## Limites

- Les données et l'état de départ étaient synthétiques, donc la durée réelle sera plus longue (9 min 42 s pour V116).
- Les pannes étaient injectées par une enveloppe autour de la commande `docker`.
- L'environnement n'atteint ni `quay.io` ni le stockage des attestations de GitHub. L'image Keycloak, à l'empreinte
  exacte, venait de Docker Hub ; les attestations venaient de l'API de GitHub. Leur vérification n'a pas été modifiée.
- Pour joindre GitHub depuis ce réseau, Core a reçu l'adresse d'un proxy et son certificat dans la configuration de la copie.
  L'image publiée n'a pas été modifiée.
- Les réponses aux dialogues venaient d'un client scripté. Le vrai dialogue de Claude Code n'a pas encore été vu.

## Avant la mise à jour réelle

1. Lancer `continuity_check.py` avec l'historique réel et l'archive publiée, en lecture seule.
2. Vérifier l'espace libre.
3. Télécharger d'avance les images par leur empreinte. ops-43 le fait désormais avant l'arrêt des services, mais le faire à
   part raccourcit l'opération.

ops-43 est inscrit comme prédécesseur authentifié. Le suivant doit déclarer la nouvelle application et les neuf
applications déjà déclarées par ops-43.
