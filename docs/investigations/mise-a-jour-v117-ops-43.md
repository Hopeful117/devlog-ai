# Mise à jour de l'installation conservée vers V117 et ops-43

Suite de la [répétition](repetition-v117-ops-43.md), faite le 2026-12-29 avec l'accord de l'utilisateur. **Réussie du premier
coup.** Elle installe les Stories 0323 (ajouter un projet depuis Claude) et 0324 (mise à jour interrompue sans blocage).

| Contrôle | Résultat |
|---|---|
| `continuity_check.py`, avec l'historique réel et l'archive publiée | Réussi, 22 transitions |
| Images téléchargées d'avance, ops-43 installé, contrôle préalable | Réussis |
| `development-update` | Réussi en 7 min 19 s, cinq services sains, schéma V117 |
| Données réelles | Aucune ligne perdue ; une migration en plus, la nouvelle table `project_agent_access`, vide, et le reçu d'ops-43 |
| Réglages | Gestion des projets et surveillance toujours activées |
| Journaux de Core et de l'AI Engine | Aucune erreur depuis le redémarrage |
| Sauvegarde `avant-v117.age` | 2,5 Go ; sa restauration n'a pas été essayée. 86 Go libres |

La mise à jour a attendu la fin d'un import automatique avant de commencer.

## Surveillance (Story 0321)

Après le redémarrage de Core, la surveillance a repris seule : les neuf dépôts ont été vérifiés en moins d'une minute, et un
import de `trading-os` s'est terminé (2 commits). Cela répond au critère 7 de la
[Story 0321](../stories/0321-automatic-follow-up-on-installation/story.md). L'essai de sept jours continue.

## Raccordement de Claude

Claude Code et Claude Desktop désignent ops-43, avec l'accord de l'utilisateur. Une seule valeur a changé dans chaque fichier.
Avec le réglage de Claude Code, le connecteur démarre en 33 s, pour une limite de 60 s, et annonce 45 outils, dont
`register_project`. `list_projects` est maintenant annoncé en lecture seule. Le démarrage depuis Claude Desktop n'a pas été essayé.

## Reste à faire

- L'utilisateur ajoute un vrai projet depuis Claude et voit le dialogue. L'acceptation des Stories 0323 et 0324 vient après.
- Une vraie mise à jour interrompue n'a pas été provoquée ici : ce cas repose sur la répétition.
