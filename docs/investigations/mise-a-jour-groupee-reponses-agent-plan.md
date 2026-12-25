# Plan : installer les corrections de sélection des preuves

Rédigé et exécuté le 2026-12-25. **L'application est installée et vérifiée ; il reste à raccorder Claude avec ops-39.**
La procédure est celle de la [mise à jour précédente](mise-a-jour-installation-decisions-claude-plan.md).

## Résultat

| Élément | Valeur |
|---|---|
| Application installée | `v0.0.0-dev.51850635057`, source `44e75c3d` |
| Candidate | `647603c2767de3c7c3351637d47579926fcc2d20f85b326de6edf716a08e9f1c` |
| Manifeste de version | `4edd990363434074beb6d60f3ba366d3bf06b3e506e5dad3351337e398331caa` |
| Gestionnaire | ops-38, `b2030b12a83dc7bfdefbfac018cc2046999072ed12922812ca3df2c46c878acf` |
| Mise à jour | Réussie en 11 min 24 s ; schéma et données identiques avant et après |

L'étape 6 a échoué : le lanceur de Claude refuse ops-38, car l'historique des versions dépasse une limite du code.
La correction est décrite dans
[sa Story](../stories/bugfix-operations-succession-bound/story.md). Elle demande un ops-39, sans changer l'application :

1. Fusionner la correction (accord).
2. Publier ops-39 avec ops-38 comme prédécesseur et les cinq applications déjà déclarées par ops-38 (accord).
3. Refaire `continuity_check.py` avec l'archive publiée et sa signature, puis `install-operations` (accord).
4. Remplacer l'empreinte dans les deux configurations de Claude et tester une vraie connexion.

La suite de ce document est le plan d'origine.

## Ce que la mise à jour apporte

| PR | Effet |
|---|---|
| [481](https://github.com/Hopeful117/devlog-ai/pull/481) | Les fichiers trouvés par DevLog sont livrés avec leur contenu |
| [483](https://github.com/Hopeful117/devlog-ai/pull/483) | Leur pertinence mesurée compte dans le classement et la livraison |
| [485](https://github.com/Hopeful117/devlog-ai/pull/485) | Les mots accentués ne sont plus coupés en fragments |

Seul Core change. Il n'y a ni migration, ni nouveau réglage, ni changement du serveur MCP, de l'AI Engine, de
l'interface ou du gestionnaire. Le schéma reste en V113.

## État installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.51815096151`, source `bf7121a3` |
| Manifeste de version | `9a8b9a04b1b4bed56fd682d43951a1939805136f04776d52df82acc3b3b55259` |
| Candidate | `14c42c82d718332e9b051efa2cc748c1e1101eda9ee557e24f3f4cfbdc222338` |
| Gestionnaire | ops-37, `9934ebb22c06d2be67e8defbeda9525cf21a4ef047ff4389e4ed1570b51faee8` |
| Espace disque | 63 Go libres ; une sauvegarde prend environ 2,2 Go |

ops-37 ne connaît que les applications déjà publiées : il faut donc un ops-38, qui déclare la nouvelle.

## Étapes

1. **Fusionner** la PR qui déclare ops-37 et contient ce document. La PR 485 est déjà dans `main` (`a01b30e2`).
2. **Publier la candidate (accord 1)** : « DevLog Development Candidate » sur `main`, avec comme prédécesseur la version,
   le manifeste et la candidate installés. Environ 20 minutes.
3. **Répéter ops-38 en local avec la vraie candidate** : fabrication, `prepublication_gate.py`, puis
   `succession_check.py`. Arrêt et revue ensemble en cas d'échec.
4. **Publier ops-38 (accord 2)** : « Operations release », `development_only`, prédécesseur ops-37. Les cibles sont la
   nouvelle application **et les quatre déjà déclarées par ops-37** ; en retirer une fait échouer la CI.
5. **Installer (accord 3)** : `install-operations`, `development-inspect`, `development-preflight`, puis
   `development-update`. Vous lancez cette dernière commande et tapez `yes`. La fois précédente, elle a pris 8 min 22 s ;
   DevLog est indisponible pendant une partie de ce temps.
6. **Raccorder Claude** : remplacer l'empreinte d'ops-37 par celle d'ops-38 dans `~/.claude.json` (`devlog`) et
   `~/.config/Claude/claude_desktop_config.json` (`devlog-app`), puis rouvrir l'application.
7. **Vérifier** : schéma V113, mêmes nombres de projets, propositions, décisions et insights, connexion du lanceur.

Cibles déjà déclarées, au format `candidate:version` :

```text
14c42c82d718332e9b051efa2cc748c1e1101eda9ee557e24f3f4cfbdc222338:9a8b9a04b1b4bed56fd682d43951a1939805136f04776d52df82acc3b3b55259
67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6:b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e
dc6ef2d8d7237582788ab3fa94c7c1eef3a31386d8543f300058d1af21ae172c:2167c17077b1e0a1288a965c68cc2b69cc268d69c3e24870fba52bec42a4a221
e9641409c1228ae0162bf231f518265dd06551ccb1191003bed68e0e1d75d694:1054fa601bd40000ea4e555150435251a5af8384a545dafb483e2ad06cd84876
```

## Répétition déjà faite

ops-38 d'essai, fabriqué en local sans la nouvelle application, qui n'est pas encore publiée :

| Vérification | Résultat |
|---|---|
| Signature et empreintes d'ops-37 publié | Vérifiées |
| Deux fabrications d'ops-38 | Fichiers identiques |
| Contrôle avant publication, d'ops-37 vers ops-38 | Réussi |
| Contrôle de succession dans une installation jetable | Réussi en 4 min 41 s |

Cette répétition ne couvre ni la nouvelle application, ni les données réelles. L'étape 3 couvre le premier point.

## Retour en arrière

- Avant `development-update` : ops-38 peut rester, l'application n'a pas changé.
- Échec pendant la mise à jour : ne rien relancer, lire l'état avec `reconcile`.
- Après : restaurer la sauvegarde dans une nouvelle destination. Ce qui a été enregistré depuis serait perdu.

## Après l'installation

Utiliser DevLog sur de vraies tâches et observer les réponses. Point à surveiller : davantage de fichiers de code sont
retenus, au détriment surtout des commits. Une question purement historique peut y perdre.
