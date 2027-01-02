# Préparation de la mise à jour vers V119 et ops-47

Préparé le 2027-01-02 à la demande du propriétaire. **Installé le 2027-01-02** (voir « Résultat »). Préparé depuis `origin/main` `9de73f08`
(PR 522, estimation des jetons, et 523, Story 0329). L'installation conservée était alors en V118 avec ops-46.

## État installé

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.53187058410`, source `24beada2` |
| Candidate | `64a8abb960107e1541551c8f97caed24afb48d3690ac57b4a7496759fa5af8ba` |
| Manifeste de version | `6441a43989c2d1a3b549e6b428ab230211629e685d9c8f5d8e27f1908a79f173` |
| Gestionnaire | ops-46, `64d4f12a2195f176522a3a042a35143b57b8ee7bbdd720d02d2a7be88bbec044` |

## Vérifié en local

| Contrôle | Résultat |
|---|---|
| Épingle d'ops-46 (PR 524) | archive et signature locales acceptées par la vérification de provenance |
| Outillage depuis ops-46 | un outil de plus dans le superviseur MCP, le README et un test |
| Archive ops-47 d'essai (nouvelle application remplacée par des empreintes factices) | construite |
| `continuity_check.py` sur l'historique réel avec cette archive | `PASSED`, 26 transitions |
| V1 à V118 puis V119 sur une base jetable avec des lignes dans les trois tables touchées | appliquée ; anciennes lignes gardées, racines à NULL, `SET_DOCUMENT_ROOTS` sans source refusé ; base supprimée |

La base jetable n'a que des données synthétiques et les migrations ont été appliquées par `psql`, sans Flyway ni Core.
Non fait en local : `succession_check.py`, qui démarre les cinq services (mémoire libre insuffisante au moment de la
préparation, et il faut la vraie candidate avant de publier).

## Étapes

1. Fusion de la PR 524.
2. Publier « DevLog Development Candidate » depuis `main` (environ 27 min), prédécesseur `v0.0.0-dev.53187058410`,
   manifeste `6441a439…`, candidate `64a8abb9…` (valeurs complètes ci-dessus). Sa vérification de compatibilité porte la
   montée V118 vers V119.
3. Construire l'archive ops-47 en local avec la vraie candidate et lancer `succession_check.py`.
4. Publier « Operations release » ops-47, `development_only`, prédécesseur authentifié ops-46, avec pour
   `application_targets` la nouvelle paire suivie des douze d'ops-46 (toute la chaîne doit rester).
5. `continuity_check.py` avec l'historique réel et l'archive publiée.
6. Répétition sur une copie jetable, de V118 à V119. À préparer d'emblée : références d'images dans `.env`, fichiers de
   stockage vides du moteur IA, la table vide manquante, les candidates locales (`development-candidates/`), ports 18084 et
   18092 retirés.
7. `install-operations`, puis `development-update` lancé par le propriétaire.
8. Empreinte d'ops-47 dans `~/.claude.json` (`devlog`) et la configuration de Claude Desktop (`devlog-app`).
9. Story 0329 sur `trading-os` : `set_source_document_roots`, synchronisation des Stories, sans modèle ni embedding.
   L'indexation (`start_adr_indexing`, `start_story_indexing`) demande un accord à part.
10. Un run réel pour la PR 522 : estimation au moins égale au compte du fournisseur et au plus 1,3 fois.

Un échec aux étapes 2 à 6 arrête le parcours pour revue.

## À surveiller

- L'installation conservée est le projet Compose `dlrestore-ccb816f60a504aa5` (`permanent/.compose-project`), malgré son
  nom : **ne jamais l'arrêter ni la supprimer comme une pile de test**. Les essais jetables créent aussi des projets
  `dlrestore-…` : n'enlever que ceux qu'on a créés, identifiés par leur dossier de travail Compose.
- Elle occupe les ports 18084 et 18092 : la répétition sur copie doit retirer les siens.
- Disque : 50 Go libres ; une sauvegarde prend environ 2,3 Go.

## Résultat (2027-01-02)

| Élément | Valeur |
|---|---|
| Application | `v0.0.0-dev.53223753255`, source `a90c8526` |
| Candidate | `6e622bfdec1b462f10bf0aab840ca1f92a36ac179a9a90827802d86e83bded9f` |
| Manifeste de version | `4bec7fe27ee311132a574cd3af7a17fd7d4db2e802f66a215f20ac88a4e4563d` |
| Gestionnaire | ops-47, `ec5dc57555b8516d74bca2d18035bf506941c0562474fef243447bde7ae1599a` |
| Mise à jour | Réussie : cinq services sains, V119, aucune table avec moins de lignes, aucune erreur de Core ni du moteur IA |

- `succession_check.py` réussi (301 s) ; `continuity_check.py` réussi avec l'archive publiée, 26 transitions.
- Répétition sur copie réussie. La copie a été complétée à la main : `.env` avec les références d'images de l'installation
  conservée, les trois fichiers SQLite du moteur IA, `provider_credentials` avec ses colonnes ajoutées après coup.
- Story 0329 sur `trading-os` (`42f3e848`) : 119 ADR éligibles ; 301 Stories enregistrées, 27 ignorées (12 sans numéro
  simple, 15 en double).
- Story 0329, cible documentaire **non atteinte** : cinq `ADR_DOCUMENT` sous `docs/architecture/adr` sont candidats, aucun
  n'est retenu parmi les 60 éléments ; aucun `STORY_DOCUMENT` (`story-lexical.enabled=false`). Les index sémantiques de
  `trading-os` n'étaient pas démarrés.
- Index ADR de `trading-os` lancé ensuite avec l'accord du propriétaire : `COMPLETE`, 119/119 documents, 361/361
  fragments, aucun échec, environ 13 minutes avec des suspensions sur la limite de débit. Même question
  rejouée ensuite (tâche `c3bc77d3`, 132 045 jetons comptés) : l'omission `COVERAGE_ABSENT` a disparu et les candidats ADR
  changent (ADR-105, 104, 028, 031, 048, scores 58 à 64), mais **aucun n'est retenu** : tous sont rejetés avec
  `EVIDENCE_ITEM_BUDGET_EXCEEDED`. La cible documentaire de la Story 0329 reste non atteinte ; l'index seul ne suffit pas.
- PR 522 : tâche `d53c001e`, 132 051 jetons comptés. L'estimation n'est pas enregistrée ; reconstruite à partir des
  données stockées, elle est entre 132 792 et environ 158 000 (1,01 à 1,2 fois le compte).
- Non vérifié : restauration de la sauvegarde `avant-ops47.age`.
