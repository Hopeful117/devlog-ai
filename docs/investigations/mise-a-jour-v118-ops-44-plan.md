# Préparation de la mise à jour vers V118 et ops-44

Préparé le 2027-01-01 à la demande du propriétaire. **Rien n'est publié ni installé.** Source : `origin/main` `86320f64`
(Stories 0325 et 0327). L'installation conservée est en V117 avec ops-43.

## Vérifié

| Contrôle | Résultat |
|---|---|
| Différences d'outillage depuis `2a442ebe` | superviseur MCP (un outil à dialogue de plus), README, un test ; ops-43 est déjà déclaré comme prédécesseur authentifié |
| Opérateur (Story 0327) | un enrôlement actif correspond à l'installation et à l'émetteur configurés, et c'est un propriétaire de projet |
| Espace libre | 61 Go |

Aucune PR préalable n'est nécessaire.

## Étapes

1. Cinq questions rejouées à 2500 sur la version actuelle (appels validés dans la Story 0327).
2. Publier « DevLog Development Candidate » depuis `main` (environ 27 min), prédécesseur `v0.0.0-dev.52557019231`,
   manifeste `83be6fc523bf594b4491845e81bab8534be84a3f82e84631d086bf53dae7babc`, candidate
   `229b61f5ac166c2a4f88ecabfe95ec14929a94461d2ec1980a5a7429c259dc4f`.
3. Construire l'archive en local et lancer `succession_check.py` avant toute signature.
4. Publier « Operations release » ops-44, `development_only`, prédécesseur authentifié ops-43
   (`a9de8bc275796ab7a29f757e55020a0daf47020531bccde224a4b9412d214314`), avec pour `application_targets` la nouvelle paire
   suivie de celles d'ops-43 :

```text
229b61f5ac166c2a4f88ecabfe95ec14929a94461d2ec1980a5a7429c259dc4f:83be6fc523bf594b4491845e81bab8534be84a3f82e84631d086bf53dae7babc,02a59dcdcdc0cccc79bd8ca020fe3105fd03f0e4e95ffe1b49a83dfdae9698d8:3f4b7bf9401fac27ec36636076a8a292d508efac9f0d56fd065942283121d208,14c42c82d718332e9b051efa2cc748c1e1101eda9ee557e24f3f4cfbdc222338:9a8b9a04b1b4bed56fd682d43951a1939805136f04776d52df82acc3b3b55259,647603c2767de3c7c3351637d47579926fcc2d20f85b326de6edf716a08e9f1c:4edd990363434074beb6d60f3ba366d3bf06b3e506e5dad3351337e398331caa,67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6:b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e,b13186e28bbdbc533316aa4c0b544a653026fc08d3aefcfede48f30a10b35ed0:ec6e735d480763fc71a77b9803ab793dc0d600c165d8a244a38b6739764ee4ef,ccbc967cbe6ec19622a03e795fd4399fb4f9e27fd2f67c78239d8a79ed7679a5:afa816c387f41f3e123cf1c4bdf80b77984415798a284be8cac2f8f7bd4a4b94,dc6ef2d8d7237582788ab3fa94c7c1eef3a31386d8543f300058d1af21ae172c:2167c17077b1e0a1288a965c68cc2b69cc268d69c3e24870fba52bec42a4a221,e9641409c1228ae0162bf231f518265dd06551ccb1191003bed68e0e1d75d694:1054fa601bd40000ea4e555150435251a5af8384a545dafb483e2ad06cd84876
```

5. `continuity_check.py` avec l'historique réel et l'archive publiée.
6. Répétition sur une copie jetable, de V117 à V118.
7. `install-operations`, puis `development-update` lancé par le propriétaire.
8. Empreinte d'ops-44 dans `~/.claude.json` et la configuration de Claude Desktop, avec son accord.
9. Vérifier le réglage, passer à 6000, rejouer cinq questions et les deux demandes Trading OS.

Un échec à l'une des étapes 2 à 6 arrête le parcours pour revue, sans enchaîner un correctif.

## Mesure à 2500, avant la mise à jour (2027-01-01)

Révisions figées sur celles des demandes d'origine ; à rejouer à l'identique à 6000.

| Tâche | Projet | Révision | Issue | Tokens de sortie | Durée |
|---|---|---|---|---|---|
| `20e2c458` | trading-os | `6b7567e7` | coupée | inconnus | 48 s |
| `29d31132` | trading-os | `ef9552ac` | coupée | inconnus | 47 s |
| `fbbbcc92` | claude-context-optimizer | `8b30bc5b` | terminée | 1944 | 37 s |
| `755d7f20` | devlog-ai | `be39d47d` | coupée | inconnus | 47 s |
| `d17e453b` | devlog-ai | `be39d47d` | coupée | inconnus | 49 s |

## Version candidate

Lancée le 2027-01-01 depuis `86320f64` : exécution 53143018360.

Réussie. Application `v0.0.0-dev.53143018360`, candidate
`4ab09bc392cc128bb5399322ae0d2c27de7e646f9ba39f3d17412ea1f2c76cf2`, manifeste de version
`19733c4c8b34aab8cc7cab304a793dd89450ca2574cda9583712bba678099c50`.

## ops-44 (étapes 3 à 5, 2027-01-01)

- Succession sur l'archive construite en local : `PASSED` (711 s).
- Publication : exécution 53147683897, réussie. Archive
  `b85efabd76070f655782cc308cb1e907036045de5fafd3ea4723c9b9f1721b2b`, gestionnaire
  `d0a0b84e89ce8688cd7f4cc31d88f9c063a582662205cdb2d3f80891729d31d8`.
- L'archive publiée diffère de l'archive locale par son seul manifeste, qui déclare en plus rc.19 et rc.20 : la
  construction locale n'avait pas reçu ces prédécesseurs. La publication a relancé la succession sur ses propres octets.
- Continuité sur une copie de l'historique réel, avec l'archive publiée et son attestation : `PASSED`, 23 transitions.

## Répétition V117 vers V118 (étape 6, 2027-01-01)

Réussie sur une copie jetable, en version réduite acceptée par le propriétaire, puis supprimée. Départ : application
`v0.0.0-dev.52557019231` et ops-43 publiés.

| Étape | Résultat |
|---|---|
| Installation d'ops-44 par ops-43, provenance vérifiée | `INSTALLED`, succession enregistrée |
| `development-preflight`, puis `development-update` | Réussis, sauvegarde V117 créée |
| Après la mise à jour | Cinq services sains, schéma V118, succession et baseline conservées, aucune erreur de Core |
| Réglage sans enrôlement d'opérateur | Lecture permise, changement refusé (403) |
| Réglage avec enrôlement | Changement 2500 vers 7000 accepté et historisé ; valeur attendue fausse refusée (409) ; 10 refusé (400) |

Limites : données, enrôlement et utilisateur synthétiques ; port 18084 retiré de la copie par une enveloppe autour de
`docker` ; fichiers de stockage vides du moteur IA créés à la main ; aucune panne provoquée ; aucun appel au modèle, donc
l'effet du réglage sur une réponse n'est pas observé ; restauration de la sauvegarde non essayée.

## Installation d'ops-44 (étape 7, 2027-01-01)

Faite avec l'accord du propriétaire : `INSTALLED`, succession enregistrée, conteneurs inchangés et sains. Images de la
nouvelle application téléchargées d'avance ; `development-inspect` puis `development-preflight` réussis. Le connecteur de
Claude démarre avec ops-44 en 32 s (45 outils). Les configurations de Claude désignent encore ops-43 : tant qu'elles ne
sont pas changées, un nouveau démarrage du connecteur est refusé. `development-update` reste à lancer par le propriétaire.

Configurations de Claude Code et de Claude Desktop passées à ops-44 avec l'accord du propriétaire (une seule valeur changée
dans chaque fichier, copies `*-avant-ops44-20270101.json` dans `~/devlog-standalone/backups`). Le connecteur démarre avec
chacune : 28 s et 21 s, 45 outils.

## Mise à jour et mesure à 6000 (étapes 7 à 9, 2027-01-01)

`development-update` lancé par le propriétaire : cinq services sains, schéma V118, aucune table n'a moins de lignes qu'au
relevé d'avant V117, aucune erreur de Core ni de l'AI Engine au démarrage, sauvegarde `avant-v118.age` de 2,3 Go (restauration
non essayée). Réglage passé de 2500 à 6000 depuis Claude, après confirmation dans le dialogue.

| Demande | Tâche | Issue à 6000 | Tokens de sortie | Durée du moteur |
|---|---|---|---|---|
| trading-os, hypothèses IA | `a245120f` | terminée | 3458 | 66 s |
| trading-os, plan manuel | `f6b31813` | terminée après une reprise | 4317 puis 3871 | 152 s |
| claude-context-optimizer | `8417d1ec` | terminée | 2001 | 37 s |
| devlog-ai, installation interrompue | `5baa5c2c` | terminée | 5308 | 98 s |
| devlog-ai, écriture du lecteur | `f9cd5b81` | terminée | 3143 | 61 s |
| Demande d'origine, Story 0237 | `76cc5875` | terminée | 1355 | 26 s |
| Demande d'origine, hypothèses IA avec fichiers | `85201618` | terminée | 3126 | 59 s |

À 2500, 4 des 5 questions étaient coupées ; à 6000, les 5 aboutissent. La reprise de `f6b31813` vient d'une première
réponse de format invalide, pas d'une coupure. La réponse la plus longue (5308) laisse environ 700 tokens de marge. Les
réponses restent de confiance `LOW` et commencent par `NOT_ESTABLISHED` pour les deux lues en détail et les demandes
d'origine : les passages retenus ne contiennent pas le texte des décisions demandées (lot 4).
