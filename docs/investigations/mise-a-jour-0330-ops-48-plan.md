# Préparation de la mise à jour avec la Story 0330

Préparé le 2027-01-02 à la demande du propriétaire, depuis `origin/main` `82bfb65a` (PR 526). **Rien n'est publié ni
installé.** Objectif : la cible documentaire de la Story 0329 sur `trading-os` (au moins un `ADR_DOCUMENT` et un
`STORY_DOCUMENT` pour la question sur l'autorisation d'un plan de trade par le domaine Risk).

## État installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.53223753255`, source `a90c8526`, schéma V119 |
| Candidate | `6e622bfdec1b462f10bf0aab840ca1f92a36ac179a9a90827802d86e83bded9f` |
| Manifeste de version | `4bec7fe27ee311132a574cd3af7a17fd7d4db2e802f66a215f20ac88a4e4563d` |
| Gestionnaire | ops-47, `ec5dc57555b8516d74bca2d18035bf506941c0562474fef243447bde7ae1599a` |

Depuis `a90c8526`, `main` n'ajoute que la Story 0330 (PR 526) : **aucune migration**.

## Ce qui manque pour la Story

La composition livrée à l'installation (`tools/standalone/compose.yaml`, et celle de la version installée) **ne transmet
pas** `RETRIEVAL_STORY_LEXICAL_ENABLED` au Core. Une ligne dans `.env` n'aurait donc aucun effet. Seul le
`docker-compose.yml` de développement la transmet. Sans cette variable, `trading-os` n'a aucun candidat
`STORY_DOCUMENT`.

## Choix à faire

| Option | Effet | Coût |
|---|---|---|
| **A, recommandée** : exposer d'abord le réglage, puis une seule mise à jour | ADR et Story vérifiables ensemble | une petite Story de plus avant de publier |
| B : installer la 0330 seule maintenant | ADR seulement | un second cycle complet pour les Stories |

## Étape 0 (option A) : exposer le réglage — Story et autorisation à part

Sur le modèle de la Story 0297 :

- `RETRIEVAL_STORY_LEXICAL_ENABLED` (défaut `false`) dans le service `core` de `tools/standalone/compose.yaml` ;
- son nom dans la liste des variables que `compose.sh` retire de l'environnement ;
- les listes de réglages de `fresh_cutover.py` et `historical_migration.py`, et leurs tests ;
- à vérifier avant de coder : que les contrôles d'identité de l'installation acceptent une variable de plus dans le
  service `core` lors d'une montée.

La recherche sémantique des Stories reste hors périmètre : elle envoie du contenu au fournisseur d'embeddings.

## Étapes

1. Fusion de la PR 525 (elle déclare ops-47 comme prédécesseur ; encore ouverte).
2. Publier « DevLog Development Candidate » depuis `main` (environ 27 min), prédécesseur
   `v0.0.0-dev.53223753255`, manifeste et candidate ci-dessus.
3. Construire l'archive ops-48 en local avec la vraie candidate, lancer `succession_check.py` puis
   `continuity_check.py --installation /home/ludo/devlog-standalone/permanent`.
4. Publier « Operations release » ops-48, `development_only`, prédécesseur authentifié ops-47, avec pour
   `application_targets` la nouvelle paire suivie de toutes celles d'ops-47.
5. Relancer `continuity_check.py` avec l'archive publiée.
6. Répétition sur une copie jetable de l'installation. À préparer d'emblée : références d'images dans `.env`, les trois
   fichiers SQLite du moteur IA, `provider_credentials` avec ses colonnes ajoutées, candidates locales, ports 18084 et
   18092 retirés. En option A, y vérifier que le Core reçoit bien la variable.
7. `install-operations`, puis `development-update` **lancé par le propriétaire** dans son terminal.
8. Empreinte d'ops-48 dans `~/.claude.json` (`devlog`) et la configuration de Claude Desktop (`devlog-app`), puis
   redémarrage de l'application Claude.
9. Option A : ajouter `RETRIEVAL_STORY_LEXICAL_ENABLED=true` au `.env` de l'installation et recréer le Core, **avec
   l'accord du propriétaire**.
10. Rejouer la question sur `trading-os` avec `get_documentary_engineering_context` (ni modèle ni embedding), à la
    révision `42f3e848f365c3abaa045bdc759329eee91e1e63`.
11. Avec un accord à part (embedding de la question, puis modèle) : la même question par `devlog_story_agent`, qui est
    le cas où les ADR étaient rejetés.

Un échec aux étapes 2 à 6 arrête le parcours pour revue.

## Critères de réussite

- Cinq services sains, schéma toujours V119, aucune table avec moins de lignes.
- Étape 10 : au moins un `ADR_DOCUMENT` ; en option A, au moins un `STORY_DOCUMENT`.
- Étape 11 : `SELECTED_BY_DOCUMENT_FLOOR` dans les décisions de sélection.

Aucune Story pertinente n'est garantie : la pertinence des documents livrés n'est pas mesurée.

## À surveiller

- L'installation conservée est le projet Compose `dlrestore-ccb816f60a504aa5` : ne jamais l'arrêter ni la supprimer
  comme une pile de test.
- Avant l'étape 6, vérifier la mémoire libre : `succession_check.py` démarre cinq services.
