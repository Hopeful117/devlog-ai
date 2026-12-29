# Mise à jour de l'installation conservée vers V115 et ops-41

Étapes 1 à 3 de la [Story 0321](../stories/0321-automatic-follow-up-on-installation/story.md), faites le 2026-12-29
avec les accords A1 (publication) et A2 (mise à jour). **Réussie.** La surveillance des dépôts reste désactivée.

## Ce qui est installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.52428756732`, source `9d7ea02f` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52428756732)) |
| Candidate | `ccbc967cbe6ec19622a03e795fd4399fb4f9e27fd2f67c78239d8a79ed7679a5` |
| Manifeste de version | `afa816c387f41f3e123cf1c4bdf80b77984415798a284be8cac2f8f7bd4a4b94` |
| Gestionnaire | ops-41, `c8af7bc0f6c27aa1b9b95ec355cd9f9857a5aa58e47872c3873c7d952d512e7e` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52432646564)) |
| Archive ops-41 | `5eae67337588f359bc510a97a0edc4c3296f29b000bf827609b7998cc5badf8f` |
| Schéma | V114 vers V115 |

## Contrôles avant l'installation

| Contrôle | Résultat |
|---|---|
| Publication de l'application, avec sa propre répétition de mise à jour | Réussie |
| ops-41 : contrôle avant publication et succession depuis ops-40, sur l'archive exacte, avant signature | Réussis |
| Signature d'ops-41 publié | Vérifiée |
| Installation d'ops-41 publié par ops-40, sur une installation jetable | Réussie, succession enregistrée |
| `development-inspect`, puis `development-preflight` | Réussis |
| `development-update` | `SUCCEEDED` / `VERIFIED` en 87 s, cinq services sains, schéma V115 |
| Données synthétiques | Conservées ; seule table nouvelle : `repository_observation_failures`, vide |
| Sauvegarde V114 restaurée à part | `VERIFIED_ISOLATED_RESTORE` |

Limites : les données et l'état de départ étaient synthétiques. L'environnement de répétition n'atteint ni `quay.io` ni
le stockage des attestations de GitHub. L'image Keycloak, à l'empreinte exacte, venait de Docker Hub et n'a pas été
retéléchargée ; les attestations venaient de l'API de GitHub. Leur vérification par `gh` n'a pas été modifiée.

## Mise à jour réelle

| Contrôle | Résultat |
|---|---|
| `continuity_check.py`, avec l'historique réel et la vraie signature | Réussi, 20 transitions |
| Images téléchargées d'avance, puis ops-41 installé et contrôle préalable | Réussis |
| `development-update`, lancé par l'utilisateur | `SUCCEEDED` / `VERIFIED` en 9 min 19 s, cinq services sains |
| Schéma | V115 |
| Données réelles | Mêmes nombres de lignes dans 72 des 74 tables ; un reçu d'ops-41 et une migration en plus ; nouvelle table vide |
| Journaux de Core et de l'AI Engine | Aucune erreur dans les premières minutes |

La sauvegarde réelle `avant-v115.age` (2,46 Go) a été vérifiée par la mise à jour, mais sa restauration n'a pas été
essayée. `continuity_check.py` était prévu avant la publication ; il a tourné après, avant l'installation d'ops-41, car
il ne peut lire l'historique réel que sur la machine de l'utilisateur.

## Problème trouvé : une mise à jour interrompue bloque la suivante

Un premier essai a échoué pendant le téléchargement des images, après la sauvegarde et avant toute migration. Le
gestionnaire a bien redémarré l'ancienne version, saine. Mais il a enregistré cet échec (`FAILED_PRE_MIGRATION`) à la
place de la dernière mise à jour réussie, et l'essai suivant est refusé : « active Development release does not match
retained candidate evidence ». D'après le code, `active_development_target` exige que le dernier enregistrement soit un
succès ; aucune commande trouvée ne rétablit cet état.

Précaution prise pour cette mise à jour : télécharger d'avance les images par leur empreinte. Cela réduit le risque sans le
supprimer, car le gestionnaire interroge encore les registres. La correction demande une Story séparée.

## Pour la prochaine version

ops-41 est inscrit comme prédécesseur authentifié. Le suivant doit déclarer la nouvelle application et les sept
applications déjà déclarées par ops-41.
