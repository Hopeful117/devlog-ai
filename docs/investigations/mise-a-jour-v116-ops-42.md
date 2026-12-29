# Mise à jour de l'installation conservée vers V116, et début de la surveillance

Suite de la [répétition](repetition-v116-ops-42.md), faite le 2026-12-29 avec les accords de l'utilisateur : mise à jour,
raccordement de Claude et gestion des projets (Story 0322), puis surveillance des dépôts (Story 0321, A3).
**Réussie. L'essai de sept jours a commencé le 2026-12-29 à 15 h 10, heure de Paris.**

## Mise à jour

| Contrôle | Résultat |
|---|---|
| `continuity_check.py`, avec l'historique réel et l'archive publiée | Réussi, 21 transitions |
| Images téléchargées d'avance, ops-42 installé, contrôle préalable | Réussis |
| `development-update`, lancé par l'utilisateur | Réussi en 9 min 42 s, cinq services sains, schéma V116 |
| Données réelles | Aucune ligne perdue ; une migration en plus et la nouvelle table, vide |
| Sauvegarde `avant-v116.age` | 2,51 Go ; sa restauration n'a pas été essayée |

`KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED` vaut `true` ; seul Core a été recréé. Claude Code et Claude Desktop désignent
ops-42. Le connecteur a été démarré avec le réglage de Claude Code, pas encore depuis Claude Desktop.

## Suppression de `test-ee-validation`

L'utilisateur l'a supprimé depuis Claude à 15 h 00, par la confirmation de DevLog. L'enregistrement
`f7e94222-de65-4e6b-af9f-1ab8781e1dd6` porte l'origine `CLIENT_CONFIRMED` et un inventaire d'un seul dépôt. Les dix autres
projets sont intacts.

## Surveillance

`REPOSITORY_OBSERVATION_ENABLED` vaut `true` ; seul Core a été recréé. Observation pendant 13 minutes :

| Dépôt | Résultat |
|---|---|
| `devlog-ai` | `40cd6048` vers `494ee4c7`, importé ; index de 93 à 94 ADR, complet |
| `trading-os` | `5ce5e0ca` vers `a6e8745b`, en deux imports, car un commit est arrivé entre-temps ; aucun ADR indexé |
| Les sept autres | Vérifiés, rien à importer |

- Trois imports, tous réussis du premier coup ; aucun échec, aucune erreur dans Core ni dans l'AI Engine.
- 72 commits et 5 Stories ajoutés ; aucune analyse, tâche d'IA ni proposition créée.
- Quatre envois au fournisseur d'index, le nombre prévu pour les ADR de `devlog-ai`, seuls ADR à indexer.

Ce premier rattrapage n'est pas une des trois mesures de délai : les fusions précédaient l'activation.

## Reste à faire pour la Story 0321

1. Mesurer trois vraies fusions qui changent un ADR, et comparer la réponse de l'agent et l'interface pendant l'une d'elles.
2. Sur une installation jetable : dépôt injoignable puis rétabli, et historique réécrit.
3. Essayer une fois l'arrêt de la surveillance. Vérifier qu'elle reprend après un redémarrage de Core.

## Défaut mineur trouvé

`list_projects` est annoncé aux clients comme un outil qui modifie des données, alors qu'il ne fait que lire. Claude peut
donc demander une autorisation inutile. À corriger dans une prochaine version.
