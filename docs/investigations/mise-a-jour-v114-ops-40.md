# Mise à jour de l'installation conservée : V114 et ops-40

Exécutée le 2026-12-28, avec l'accord de l'utilisateur pour la publication, puis pour l'installation. **Réussie.**
La procédure est celle de la [mise à jour précédente](mise-a-jour-groupee-reponses-agent-plan.md).

## Ce qui est installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.52336763719`, source `40cd6048` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52336763719)) |
| Candidate | `b13186e28bbdbc533316aa4c0b544a653026fc08d3aefcfede48f30a10b35ed0` |
| Manifeste de version | `ec6e735d480763fc71a77b9803ab793dc0d600c165d8a244a38b6739764ee4ef` |
| Gestionnaire | ops-40, `b127eef915cc30dcc221899d1d86b7e04321b29dbece917e8f5f224fa5e6e41f` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52349527853)) |
| Schéma | V113 vers V114 |

Elle apporte les Stories 0311 à 0313 et 0315 à 0317, ainsi que la
[correction du 401](../stories/bugfix-frontend-sign-in-401/story.md). La recherche de Stories reste désactivée.

## Contrôles

| Contrôle | Résultat |
|---|---|
| ops-40 : deux fabrications, contrôle avant publication, succession | Réussis ; archive publiée identique à l'archive répétée |
| Continuité avec l'historique réel et la vraie signature | Réussie, 19 transitions |
| Répétition complète sur une installation jetable | V113 vers V114 en 2 min 10 s ; sauvegardes V113 et V114 restaurées isolément |
| Mise à jour réelle, lancée par l'utilisateur | `SUCCEEDED` / `VERIFIED`, cinq services sains |
| Données réelles | Mêmes nombres de lignes dans les 73 tables, sauf l'historique des migrations |
| Raccordement de Claude | Les deux configurations sur ops-40, lanceur remplacé, 41 outils |
| Site ouvert sur `localhost` | Redirigé vers `devlog.localhost` |

La répétition utilisait des données synthétiques et une signature d'ops-40 simulée. La sauvegarde réelle
`avant-v114.age` a été vérifiée par la mise à jour, mais sa restauration n'a pas été essayée. La durée réelle n'a pas
été relevée.

## Index des ADR de `devlog-ai`

**Constat.** La couverture était `INCOMPLETE` depuis le 11 décembre, avec « ADR Git object operation failed ». La cause
probable est un problème de droits sur la copie locale du dépôt ; les journaux de l'époque ont disparu.

**Pourquoi rien ne la relançait :**

- la surveillance des dépôts est désactivée (`REPOSITORY_OBSERVATION_ENABLED=false`), et elle seule fait avancer la
  révision ingérée ;
- `sync_project_history` importe les commits, mais ne fait pas avancer cette révision ;
- d'après le code, `start_adr_indexing` reprend une tentative `INCOMPLETE` de la même révision sans la relancer.

**Réparation.** Avec l'accord de l'utilisateur, la surveillance a été activée une seule fois, puis désactivée. L'index
est `ACTIVE` / `COMPLETE` à `40cd6048` : 93 ADR et 278 extraits, dont 29 envoyés au fournisseur et 249 réutilisés.
Aucune vraie recherche n'a été essayée. Tant que la surveillance est désactivée, l'index ne suit pas les prochains
changements d'ADR.

## Pour la prochaine version

ops-40 est inscrit comme prédécesseur authentifié. Le suivant doit déclarer la nouvelle application et les six
applications déjà déclarées par ops-40.
