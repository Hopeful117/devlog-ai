# Plan : mettre à jour DevLog installé et essayer les décisions depuis Claude

Rédigé le 2026-12-25, à partir d'une lecture seule de l'installation et de `main` (`d05ccb0f`).
**L'installation réelle a été mise à jour le 2026-12-25.** Chaque étape marquée « accord » a reçu votre feu vert.

**Avancement :** les étapes 1 à 4 sont faites. L'étape 5 est partielle : les décisions confirmées fonctionnent, plusieurs
essais sans enregistrement restent à faire (voir les résultats à la fin).

## But

Pouvoir accepter ou rejeter des propositions depuis Claude sur `devlog-ai`, et observer le vrai dialogue dans
l'application de bureau, comme l'ADR-094 le demande avant d'ajouter des boutons au module.

## État constaté

| Élément | Installé | Nécessaire |
|---|---|---|
| Application | `v0.0.0-dev.51330889651`, source `a9be74a0` | `main` à `d05ccb0f` ou après |
| Schéma de la base | V111 | V113 (deux migrations, aucune décision réécrite) |
| Gestionnaire (Operations) | ops-35 | une nouvelle version, ops-36 |
| Base de données | 785 Mo ; dernière sauvegarde complète 2,4 Go | une sauvegarde de plus |
| Espace disque | 71 Go libres | suffisant |
| Propriétaire de `devlog-ai` | votre compte | rien à faire |

Installation : `/home/ludo/devlog-standalone/permanent`, identité `devlog-cda8c6278d8748ec`.

## Ce qui impose l'ordre

1. **ops-35 ne connaît pas le nouveau réglage.** Son contrôle de configuration refuse tout réglage inconnu, et la
   nouvelle version de Core reçoit toujours celui-ci, même vide. ops-35 ne déclare pas non plus la nouvelle application.
   ops-36 passe donc avant l'application.
2. **ops-36 doit déclarer la nouvelle application**, qui doit donc être publiée avant lui. Il doit aussi déclarer
   l'application actuelle, sinon son installation est refusée.
3. **Le réglage s'écrit juste avant la mise à jour de l'application.** Après, il faudrait recréer Core, et le
   gestionnaire ne reconnaîtrait plus le conteneur qu'il a vérifié (`restore-restart-policy` refuserait).
4. **L'onglet Code n'utilise pas le serveur MCP installé.** Il lance celui de `/home/ludo/workspace/devlog-ai`, resté sur
   un ancien commit avec un programme du 6 décembre. Le chat de l'application utilise bien celui de l'installation.
   Sans changer l'entrée `devlog` de `~/.claude.json`, `decide_proposals` n'apparaîtrait pas dans l'onglet Code.

## Étapes

### 1. Répéter en local (accord 1) : faite le 2026-12-25, réussie

Sur une installation jetable amenée au même état : même application, ops-35, V111 et point de départ enregistré.

- installer un ops-36 local, écrire le réglage, mettre à jour l'application, vérifier V113 ;
- **mettre à jour l'application après l'enregistrement du point de départ**, ce qui n'a jamais été répété ;
- installer ensuite un ops-37 d'essai, pour vérifier que la mise à jour ne bloque pas les suivantes ;
- restaurer dans une copie isolée une sauvegarde faite après le point de départ, ce qui n'a jamais été répété non plus ;
- démarrer le lanceur de l'application de bureau avec la nouvelle version et retrouver `decide_proposals`.

Limite : la signature des versions locales est simulée. L'installation jetable est supprimée à la fin.
**Arrêt si une étape échoue** : correction par une PR avant toute publication.

Résultats, avec les images construites depuis `d05ccb0f` :

| Vérification | Résultat |
|---|---|
| Répétition officielle de la candidate, V111 vers V113 | Réussie en 4 min 55 s |
| ops-36 : deux fabrications et contrôle avant publication | Fichiers identiques, contrôle réussi |
| Installation d'ops-36 sur ops-35 | Réussie en 66 s, un reçu de succession enregistré |
| `development-preflight` avec le réglage déjà écrit | Réussi en 37 s |
| `development-update` après l'enregistrement du point de départ | Réussi deux fois, 2 min 40 s |
| Données après la mise à jour | V113, propositions, ancienne décision et point de départ conservés |
| Lanceur de bureau, programme MCP et Core réels | Connexion en 21 à 23 s ; `decide_proposals` présent, `validate_proposal` absent |
| Décisions | Refus du dialogue : rien d'enregistré. Confirmation : 1 acceptation et 2 rejets enregistrés |
| Projet non activé (`trading-os`) | Refusé avant tout dialogue |
| ops-37 d'essai après la mise à jour | Installé ; le reçu garde le passage de l'ancienne à la nouvelle application |
| Restauration isolée d'une sauvegarde V113 | Réussie |
| Restauration isolée de la sauvegarde prise par la mise à jour | Réussie : V111, point de départ et propositions présents |

Ce que la répétition ne prouve pas :

- la signature des versions locales était simulée, et `development-inspect` n'a pas été lancé, car il télécharge une
  candidate publiée ;
- la copie contenait très peu de données : les durées réelles seront plus longues (environ 13 minutes la dernière fois) ;
- la copie était sous `/tmp`, où le relais MCP refuse par sécurité de lancer un programme : le même fichier a été lancé
  depuis un autre dossier ;
- les réponses au dialogue venaient d'un client de test, pas de l'application de bureau.

### 2. Publier (accord 2) : faite le 2026-12-25, réussie

1. Lancer « DevLog Development Candidate » sur `main`, avec comme prédécesseur :
   - version `v0.0.0-dev.51330889651` ;
   - manifeste `1054fa601bd40000ea4e555150435251a5af8384a545dafb483e2ad06cd84876` ;
   - candidat `e9641409c1228ae0162bf231f518265dd06551ccb1191003bed68e0e1d75d694`.
2. Lancer « Operations release » en mode Development, version `ops-36` : cibles = application actuelle et nouvelle,
   prédécesseur = ops-35 (`9101335d…`), déjà inscrit dans `main`.
3. Vérifier signatures et empreintes.

| Publié | Identité |
|---|---|
| Candidate Development | `v0.0.0-dev.51693186479`, source `d05ccb0f` |
| Manifeste de la candidate | `dc6ef2d8d7237582788ab3fa94c7c1eef3a31386d8543f300058d1af21ae172c` |
| Manifeste de version | `2167c17077b1e0a1288a965c68cc2b69cc268d69c3e24870fba52bec42a4a221` |
| ops-36, préversion `ops-dev-36` | `a8800602d4f3225585437fb69a4a1d832b660d6ced908a5724f2f238703a8c77` |
| Archive ops-36 (SHA-256) | `e14bf81d30a370761faa886e9126cc8aaac38c91696e4efd4ddc92d17b9a2859` |

Exécutions GitHub : [candidate](https://github.com/Hopeful117/devlog-ai/actions/runs/51693186479) et
[ops-36](https://github.com/Hopeful117/devlog-ai/actions/runs/51695964371). Les vraies signatures ont été vérifiées après
téléchargement. L'archive ops-36 publiée est identique, octet pour octet, à celle fabriquée localement. ops-36 déclare
trois applications : l'ancienne V109, l'actuelle et la nouvelle.

### 3. Mettre à jour l'installation (accord 3, avec vous au terminal)

La mise à jour demande une confirmation que vous
tapez vous-même.

1. Relever l'état avant : version, schéma, nombre de décisions, de propositions et de droits par projet.
2. Installer ops-36. Les services ne redémarrent pas.
3. Garder une copie privée de `.env`, puis y ajouter `KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS=devlog-ai`.
4. Lancer `development-inspect`, puis `development-preflight` : aucun arrêt, le plan s'affiche.
5. Lancer `development-update` : sauvegarde chiffrée vérifiée, migrations, nouveaux services, contrôles.
6. Comparer avec l'état relevé en 1.

Commandes correspondantes, à lancer une par une :

```bash
P=/home/ludo/devlog-standalone/permanent
A=/home/ludo/devlog-operations-archive/ops-36
OLD=$P/operations/9101335d26e25c3b927f9772aa7a8b7f6a9081974d28a8ccca2b63e0c27e74bb/deploy.py
NEW=$P/operations/a8800602d4f3225585437fb69a4a1d832b660d6ced908a5724f2f238703a8c77/deploy.py
C=sha256:dc6ef2d8d7237582788ab3fa94c7c1eef3a31386d8543f300058d1af21ae172c
K=CLE_DE_RECUPERATION
B=/home/ludo/devlog-standalone/backups/avant-v113.age

gh release download ops-dev-36 -R Hopeful117/devlog-ai -D "$A"
python3 -I -B "$OLD" install-operations "$P" "$A/devlog-operations-ops-36.tar.gz" --bundle "$A/devlog-operations-ops-36.sigstore.jsonl"
python3 -I -B "$NEW" development-inspect "$P" "$C"
python3 -I -B "$NEW" development-preflight "$P" "$C" "$B" "$K"
python3 -I -B "$NEW" development-update "$P" "$C" "$B" "$K"
```

Le réglage s'écrit dans `.env` entre `install-operations` et `development-inspect`. Seule la dernière commande arrête les
services ; elle attend que vous tapiez `yes`.

La mise à jour précédente a pris environ 13 minutes, sauvegarde comprise. DevLog est indisponible pendant une partie
de ce temps.

### 4. Raccorder Claude (inclus dans l'accord 3)

1. Remplacer l'empreinte d'ops-35 par celle d'ops-36 dans la configuration de l'application de bureau.
2. Faire pointer l'entrée `devlog` de l'onglet Code vers le même lanceur, avec l'identité dédiée à Claude Desktop déjà
   en place. Une copie de chaque fichier est gardée pour revenir en arrière.
3. Quitter complètement et rouvrir l'application. **Cela ferme aussi cette session**, qui pourra être reprise.
4. Vérifier que `decide_proposals` est proposé et que `validate_proposal` a disparu.

### 5. Essayer le vrai dialogue (vous décidez)

Une décision est définitive : la seule confirmation porte sur une proposition dont vous avez choisi le sort.

| Essai | Résultat attendu |
|---|---|
| Refuser | Rien n'est enregistré |
| Fermer le dialogue | Rien n'est enregistré |
| Envoyer sans cocher la case | Rien n'est enregistré |
| Laisser passer 4 minutes | Rien n'est enregistré, une réponse tardive est ignorée |
| Projet non activé (`trading-os`) | Refus avant tout dialogue |
| Confirmer après plus de 20 secondes | Une décision, visible dans l'interface web comme confirmée dans le client |
| Appel suivant, plus de 5 minutes après | La session fonctionne toujours |

Le nombre de décisions est contrôlé après chaque essai. Les 13 autres propositions de `devlog-ai` pourront ensuite
être traitées en un lot.

**Dialogue ouvert par le module :** l'onglet actuel est en lecture seule et ne peut pas le montrer. Cet essai se fera avec
une version d'essai du module, au début de l'étape « boutons ».

## Résultat de la mise à jour

| Contrôle | Résultat |
|---|---|
| Installation d'ops-36 | 68 s, aucun redémarrage, premier reçu de succession enregistré |
| `development-update`, lancé par l'utilisateur | 8 min 22 s, `SUCCEEDED` / `VERIFIED` |
| Schéma | V111 vers V113 |
| Données | 400 décisions au contenu identique (toutes `LEGACY`) ; mêmes nombres de projets, insights, droits et propositions |
| Lanceur réel avec ops-36 | Connexion en 23 s, 38 outils, `decide_proposals` présent, `validate_proposal` absent, 14 propositions lues |
| Configurations de Claude | Application de bureau et onglet Code sur le même lanceur et ops-36 |

Sauvegarde : `/home/ludo/devlog-standalone/backups/devlog-cda8c6278d8748ec-before-update-20261225-v113.age` (2,2 Go). Les copies de
`.env` et des deux configurations de Claude sont dans le même dossier ; les relevés avant et après sont dans `logs`.

## Projets sans propriétaire

Je conseille de **ne pas attribuer de propriétaire maintenant**. Une décision confirmée dans Claude n'en a pas besoin.

| Projet | En attente | Proposition |
|---|---|---|
| `trading-os` | 27 | Déjà ouvert à l'agent : l'ajouter au réglage suffira, lors d'une prochaine mise à jour |
| `cv-analyzer` | 12 | À ouvrir à l'agent, ou à vous attribuer, selon l'usage prévu |
| `portfolio` | 4 | Idem |
| `sync-lab-0093` | 2 | Projet de test : sans urgence |

Chaque attribution passe par `owner_assistant.py grant`, avec une sauvegarde complète et environ 4,5 minutes d'arrêt.
Elle reste nécessaire pour décider dans l'interface web.

Variante : ajouter `trading-os` au réglage dès l'étape 3. Cela évite une seconde intervention, mais l'essai « projet non
activé » se ferait alors sur `claude-context-optimizer`.

## Retour en arrière

- **Avant la mise à jour de l'application :** ops-36 peut rester ; retirer la ligne ajoutée à `.env`.
- **Échec pendant la mise à jour :** ne rien relancer. `reconcile` lit l'état, puis on suit la procédure de reprise.
- **Après les migrations :** le retour passe par la sauvegarde, restaurée dans une nouvelle destination. Tout ce qui a été
  enregistré depuis serait perdu. Ce retour a été répété sur la copie, pas avec une sauvegarde de l'installation réelle.
- **Seule la fonction pose problème :** la désactiver demande deux gestes, répétés avec succès :
  1. mettre `KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS=` (vide) dans `.env` ;
  2. relancer **tous** les services avec `./compose.sh up -d --no-build --pull never --wait`.

  **Ne pas relancer seulement `core`** : Keycloak est recréé aussi, la passerelle garde son ancienne adresse, et Core
  redémarre en boucle. La commande complète répare cet état. Ensuite, le lanceur, la sauvegarde et la version suivante
  du gestionnaire fonctionnent ; seul `restore-restart-policy` refuse, faute de reconnaître les conteneurs.

## Défaut trouvé, sans effet sur cette installation

Une installation **toute neuve** ne peut pas restaurer ses propres sauvegardes : `postgres-init.sh` laisse la base
`keycloak` ouverte à tous les comptes PostgreSQL, et la restauration refuse cet état. Lancer `harden-roles`, puis faire une
nouvelle sauvegarde, suffit ; les sauvegardes antérieures restent refusées. L'installation réelle n'est pas concernée : sa
base a été reconstruite avec cet accès fermé. La correction se fait séparément.

## Hors de ce plan

Boutons du module, contrôle d'accès à la lecture des propositions, publication Stable, et ménage des anciennes
installations de répétition encore en marche sur la machine.

## Résultat des essais du dialogue (2026-12-25)

| Essai | Résultat |
|---|---|
| Projet non activé (`trading-os`) | Refusé avant tout dialogue, rien d'enregistré |
| Confirmer | Deux fois, après 19,8 s puis 11,7 s : 1 rejet, puis 13 en un lot |
| Refuser, fermer, envoyer sans cocher, laisser passer 4 minutes | **Pas encore essayés avec le vrai dialogue** |
| Confirmer après plus de 20 secondes, appel suivant plus de 5 minutes après | **Pas encore essayés** |
| Affichage de ces décisions dans l'interface web | **Pas encore vérifié** |

État : 400 décisions `LEGACY` et 14 `CLIENT_CONFIRMED`, aucune proposition `devlog-ai` en attente.

**Les deux dialogues étaient annoncés comme des essais de refus.** L'utilisateur a confirmé avoir lui-même coché et envoyé
dans les deux cas : aucun défaut constaté. Le premier rejet porte donc un commentaire d'essai. Il visait un doublon, dont
le sort n'avait pas été reconfirmé avant l'essai. Les 13 autres rejets avaient été demandés. Les essais restants se feront
sur de prochaines vraies propositions, avec la consigne dans un message séparé et l'accord de l'utilisateur avant
d'ouvrir le dialogue.

**Deux connexions du même nom.** Les premiers appels ont reçu `DIALOG_UNAVAILABLE`. L'application de bureau et Claude Code
déclaraient chacune une entrée `devlog`, et les appels passaient par la connexion de l'application, qui annonce
`elicitation=null`. Son entrée s'appelle maintenant `devlog-app` ; celle de Claude Code reste `devlog`. Une connexion
fournie par l'application ne peut donc pas servir à décider : il faut Claude Code ou l'interface web.
