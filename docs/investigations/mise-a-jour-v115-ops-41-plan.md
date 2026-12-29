# Mise à jour de l'installation conservée vers V115 et ops-41 : préparation

Étape 1 de la [Story 0321](../stories/0321-automatic-follow-up-on-installation/story.md). Publication faite le
2026-12-29, avec l'accord de l'utilisateur (A1). **Rien n'est installé** : la mise à jour attend l'accord A2.

## Ce qui est publié

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.52428756732`, source `9d7ea02f` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52428756732)) |
| Candidate | `ccbc967cbe6ec19622a03e795fd4399fb4f9e27fd2f67c78239d8a79ed7679a5` |
| Manifeste de version | `afa816c387f41f3e123cf1c4bdf80b77984415798a284be8cac2f8f7bd4a4b94` |
| Gestionnaire | ops-41, `c8af7bc0f6c27aa1b9b95ec355cd9f9857a5aa58e47872c3873c7d952d512e7e` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52432646564)) |
| Archive ops-41 | `5eae67337588f359bc510a97a0edc4c3296f29b000bf827609b7998cc5badf8f` |
| Schéma | V114 vers V115 |

## Contrôles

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

**Reste à faire sur la machine de l'utilisateur, avant d'installer ops-41 :** `continuity_check.py`, qui lit
l'historique réel. Il était prévu avant la publication, mais il ne peut pas tourner ailleurs.

## Problème trouvé : une mise à jour interrompue bloque la suivante

Un premier essai a échoué pendant le téléchargement des images, après la sauvegarde et avant toute migration. Le
gestionnaire a bien redémarré l'ancienne version, saine. Mais il a enregistré cet échec (`FAILED_PRE_MIGRATION`) à la
place de la dernière mise à jour réussie, et l'essai suivant est refusé : « active Development release does not match
retained candidate evidence ». D'après le code, `active_development_target` exige que le dernier enregistrement soit un
succès ; aucune commande trouvée ne rétablit cet état.

Précaution pour cette mise à jour : télécharger d'avance les images par leur empreinte. Cela réduit le risque sans le
supprimer, car le gestionnaire interroge encore les registres. La correction demande une Story séparée.
