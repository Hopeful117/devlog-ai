# Préparation de la mise à jour avec la Story 0330

Préparé le 2027-01-02 à la demande du propriétaire, depuis `origin/main` `82bfb65a` (PR 526), puis complété après la Story 0331. **Rien n'est publié ni
installé.** Objectif : la cible documentaire de la Story 0329 sur `trading-os` (au moins un `ADR_DOCUMENT` et un
`STORY_DOCUMENT` pour la question sur l'autorisation d'un plan de trade par le domaine Risk).

## État installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.53223753255`, source `a90c8526`, schéma V119 |
| Candidate | `6e622bfdec1b462f10bf0aab840ca1f92a36ac179a9a90827802d86e83bded9f` |
| Manifeste de version | `4bec7fe27ee311132a574cd3af7a17fd7d4db2e802f66a215f20ac88a4e4563d` |
| Gestionnaire | ops-47, `ec5dc57555b8516d74bca2d18035bf506941c0562474fef243447bde7ae1599a` |

Depuis `a90c8526`, la mise à jour porte les Stories 0330 (PR 526) et 0331 : **aucune migration**.

## Ce qui manque pour la Story

La composition livrée à l'installation (`tools/standalone/compose.yaml`, et celle de la version installée) **ne transmet
pas** `RETRIEVAL_STORY_LEXICAL_ENABLED` au Core. Une ligne dans `.env` n'aurait donc aucun effet. Seul le
`docker-compose.yml` de développement la transmet. Sans cette variable, `trading-os` n'a aucun candidat
`STORY_DOCUMENT`.

## Réglage exposé (option A retenue)

Le propriétaire a autorisé la Story 0331, qui ajoute `RETRIEVAL_STORY_LEXICAL_ENABLED` (défaut `false`) à la composition
standalone. Une seule mise à jour porte donc les Stories 0330 et 0331.

**L'activation reste à décider.** La Story 0314 a été acceptée avec « rien n'est activé » : la recherche des Stories est
restée éteinte. Mesure de la recherche par mots : Story attendue trouvée 6/6 et 2/2 en vocabulaire proche, 1/8 et 0/3 en
reformulation ; Story sans rapport livrée sur 1/3 et 1/1 des questions sans réponse attendue. Le réglage vaut pour tous
les projets de l'installation.

## Étapes

1. Fusion de la PR de la Story 0331 et de la PR 525 (celle-ci déclare ops-47 comme prédécesseur ; encore ouverte).
2. Publier « DevLog Development Candidate » depuis `main` (environ 27 min), prédécesseur
   `v0.0.0-dev.53223753255`, manifeste et candidate ci-dessus.
3. Construire l'archive ops-48 en local avec la vraie candidate, lancer `succession_check.py` puis
   `continuity_check.py --installation /home/ludo/devlog-standalone/permanent`.
4. Publier « Operations release » ops-48, `development_only`, prédécesseur authentifié ops-47, avec pour
   `application_targets` la nouvelle paire suivie de toutes celles d'ops-47.
5. Relancer `continuity_check.py` avec l'archive publiée.
6. Répétition sur une copie jetable de l'installation. À préparer d'emblée : références d'images dans `.env`, les trois
   fichiers SQLite du moteur IA, `provider_credentials` avec ses colonnes ajoutées, candidates locales, ports 18084 et
   18092 retirés. Y vérifier que le Core reçoit bien la variable, à `false`.
7. `install-operations`, puis `development-update` **lancé par le propriétaire** dans son terminal.
8. Empreinte d'ops-48 dans `~/.claude.json` (`devlog`) et la configuration de Claude Desktop (`devlog-app`), puis
   redémarrage de l'application Claude.
9. Ajouter `RETRIEVAL_STORY_LEXICAL_ENABLED=true` au `.env` de l'installation et recréer le Core, **seulement si
   le propriétaire décide l'activation**.
10. Rejouer la question sur `trading-os` avec `get_documentary_engineering_context` (ni modèle ni embedding), à la
    révision `42f3e848f365c3abaa045bdc759329eee91e1e63`.
11. Avec un accord à part (embedding de la question, puis modèle) : la même question par `devlog_story_agent`, qui est
    le cas où les ADR étaient rejetés.

Un échec aux étapes 2 à 6 arrête le parcours pour revue.

## Critères de réussite

- Cinq services sains, schéma toujours V119, aucune table avec moins de lignes.
- Étape 10 : au moins un `ADR_DOCUMENT` ; après activation, au moins un `STORY_DOCUMENT`.
- Étape 11 : `SELECTED_BY_DOCUMENT_FLOOR` dans les décisions de sélection.

Aucune Story pertinente n'est garantie : la pertinence des documents livrés n'est pas mesurée.

## À surveiller

- L'installation conservée est le projet Compose `dlrestore-ccb816f60a504aa5` : ne jamais l'arrêter ni la supprimer
  comme une pile de test.
- Avant l'étape 6, vérifier la mémoire libre : `succession_check.py` démarre cinq services.
