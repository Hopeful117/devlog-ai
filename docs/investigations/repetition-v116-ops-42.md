# Répétition de la mise à jour vers V116 et ops-42

Étape de publication de la [Story 0322](../stories/0322-project-administration-from-claude/story.md), faite le 2026-12-29
avec l'accord « Oui, publier et répéter ». **Réussie sur une copie jetable.** L'installation conservée n'a pas changé :
elle est toujours en V115 avec ops-41, et l'administration des projets depuis Claude n'y est pas activée.

## Ce qui est publié

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.52453786072`, source `88fa1fc8` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52453786072)) |
| Candidate | `02a59dcdcdc0cccc79bd8ca020fe3105fd03f0e4e95ffe1b49a83dfdae9698d8` |
| Manifeste de version | `3f4b7bf9401fac27ec36636076a8a292d508efac9f0d56fd065942283121d208` |
| Gestionnaire | ops-42, `bef2e4add1ac637ecfe3dde7a9040bd2512840bbe8468939f43e51c8a6842515` ([exécution](https://github.com/Hopeful117/devlog-ai/actions/runs/52457446051)) |
| Archive ops-42 | `2b4ece67f7492f3125060f5607bd29df7be2f16a43a5d48819d9ee2f6a62583c` |
| Schéma | V115 vers V116 |

Une première exécution de la publication (52449734613) est restée 31 minutes en file chez GitHub sans démarrer. Elle a été
annulée et n'a rien publié.

## Mise à jour de la copie

| Contrôle | Résultat |
|---|---|
| Signatures de l'application et d'ops-42 | Vérifiées |
| Installation d'ops-42 par ops-41 | Réussie, succession enregistrée |
| `development-inspect`, puis `development-preflight` | Réussis |
| `development-update` | Réussi en 93 s, cinq services sains, schéma V116 |
| Données synthétiques | Conservées ; seule table nouvelle : `project_administration_operations`, vide |
| Sauvegarde V115 restaurée à part | `VERIFIED_ISOLATED_RESTORE` |

## Administration des projets sur la copie mise à jour

Les images et le serveur MCP sont ceux qui sont publiés. Les réponses aux dialogues venaient d'un client scripté.

| Essai | Résultat |
|---|---|
| Shell, réglage désactivé : liste, puis suppression d'un projet sans propriétaire | Réussies, après saisie du slug |
| Shell : mauvais slug | Rien ne change |
| Shell : projet avec une décision acceptée | Demande une seconde confirmation ; sans elle, rien ne change |
| Claude, réglage désactivé | Refus avant tout dialogue |
| Claude, réglage activé : dialogue refusé, puis mauvais slug | Rien ne change |
| Claude : projet avec une décision acceptée | Refusé, avec la commande du shell |
| Claude : bon slug | Projet supprimé ; un second appel répond qu'il n'existe plus |
| Enregistrements | Une ligne par suppression, avec son origine |
| Journaux de Core et du serveur MCP | Aucune erreur |

Pour activer le réglage : ajouter `KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED=true` à `.env`, puis
`./compose.sh up -d --no-deps core`. Core seul redémarre. Le retirer et relancer la même commande le désactive.

## Limites

- Les données et l'état de départ étaient synthétiques, donc la durée réelle sera plus longue (9 min 19 s pour V115).
- L'environnement n'atteint ni `quay.io` ni le stockage des attestations de GitHub. L'image Keycloak, à l'empreinte
  exacte, venait de Docker Hub ; les attestations venaient de l'API de GitHub. Leur vérification n'a pas été modifiée.
- Le vrai dialogue de Claude Code n'a pas encore été vu.

## Avant la mise à jour réelle

1. Lancer `continuity_check.py` avec l'historique réel et l'archive publiée, en lecture seule.
2. Vérifier l'espace libre : le disque était plein à 95 %.
3. Télécharger d'avance les images par leur empreinte. Une mise à jour interrompue avant la migration bloque la suivante
   ([rapport V115](mise-a-jour-v115-ops-41.md)).

ops-42 est inscrit comme prédécesseur authentifié. Le suivant doit déclarer la nouvelle application et les huit
applications déjà déclarées par ops-42.
