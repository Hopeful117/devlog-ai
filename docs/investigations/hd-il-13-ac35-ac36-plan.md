# HD-IL-13 : plan pour AC35 et AC36

Rédigé le 2026-12-23 et complété jusqu'au 2026-12-24. **Document historique :** AC35 et AC36 sont acceptés, et la
[Story HD-IL-13](../stories/HD-IL-13-ADDITIVE-OWNERSHIP/story.md) fait foi. Il n'autorise aucune action. Les sections 1 à 3
décrivent l'état du premier jour ; les suivantes sont le journal de ce qui a été fait.

Code lu : `main` à `30ab9e55`. Les faits sur l'installation réelle viennent des documents
(dernier relevé : 2026-12-21) et devront être observés de nouveau avant toute action.

## 1. Conclusion

**La route réelle est bloquée aujourd'hui par trois défauts de code.** Ils concernent le même
maillon : le rattachement rétroactif du passage ops-15 → ops-16. L'attribution du propriétaire
(AC35), la bascule et Claude Desktop (AC36) en dépendent tous.

La répétition d'AC34 ne pouvait pas les révéler : dans son installation jetable, ce passage avait
un journal normal. Sur l'installation réelle, ce journal n'existe pas.

Il faut donc corriger ce maillon, le répéter, puis publier une nouvelle version Operations
avant toute action réelle.

## 2. Ce qui est demandé

| Critère | Preuve attendue |
|---|---|
| AC35 | Un opérateur inscrit séparément. Un seul nouveau propriétaire, ajouté par les contrôles ADR-093. Accès à `devlog-ai` accepté, accès à un autre projet refusé. Anciennes lignes inchangées. |
| AC36, transfert | Un seul écrivain transféré, après capture finale, source arrêtée et sauvegarde vérifiée séparément. |
| AC36, documentaire | Lecture documentaire stricte à une révision exacte, depuis l'espace de travail de l'installation, sans exception de confiance. |
| AC36, Desktop | Le vrai Claude Desktop charge le lanceur installé, découvre les outils, réussit une lecture autorisée et se voit refuser un accès interdit. |
| AC36, mise à jour | Une mise à jour successeur distincte, par la voie protégée, avec données, propriétaires et Desktop conservés. |

## 3. Défauts bloquants

Commande concernée : `deploy.py reconcile-first-operations-transition`.
Ces fonctions sont identiques dans ops-23, la version sélectionnée sur l'installation réelle.

| # | Défaut | Conséquence | Niveau de preuve |
|---|---|---|---|
| D-1 | L'évaluation exige que la configuration actuelle soit celle de l'opération `84942b15`. Or cette empreinte contient la version applicative et la version Operations, qui étaient alors rc.23 et ops-11. | La commande refuse toujours, avant d'écrire. La comparaison des conteneurs avec cette même opération est suspecte pour la même raison. | Lecture du code et des documents. Aucun test ne couvre l'évaluation. |
| D-2 | La vérification exige que la version qui effectue le rattachement nomme directement ops-16 comme prédécesseur. Seule ops-17 le fait ; ops-23 nomme ops-22. | Si D-1 était corrigé seul, la commande écrirait un enregistrement refusé ensuite, sans reprise prévue. | Reproduit avec des données de test. Prédécesseurs lus dans les archives. |
| D-3 | La vérification relit `.standalone-operation.json`. La bascule ne copie pas ce fichier, et une mise à jour le remplace. | Même avec un rattachement correct, la continuité serait refusée sur la destination. Desktop serait bloqué **après le point de non-retour**. | Refus reproduit pour un fichier absent et pour un fichier remplacé. Exclusion lue dans `recovery.py`. |

**Consigne : ne pas lancer cette commande sur l'installation réelle avec une version antérieure à la correction.**

**Avancement au 2026-12-23 :** principe approuvé. Correction fusionnée dans `main` (PR 433), non publiée. La continuité est acceptée avec les archives publiées ops-15 à ops-31 et
leurs vraies signatures, avant bascule, après bascule et après mise à jour. Docker et l'activation V109
sont simulés dans ce test. ADR-093 et la Story sont complétées.

Correction, sans élargir l'exception à une autre installation ou à un autre maillon :

- **D-1 :** comparer à l'activation V109 vérifiée. Garder l'identité des volumes et le reçu de l'opération `84942b15`.
- **D-2 :** accepter une version reliée à ops-16 par une chaîne de transitions authentifiées, vérifiée maillon par maillon.
- **D-3 :** se fonder sur `.source-update-receipt.json`, copie immuable que la bascule conserve. Exiger l'égalité des deux fichiers seulement au moment du rattachement.
- **Tests :** couvrir l'évaluation complète, puis la continuité avant bascule, après bascule et après mise à jour.

La correction touche des contrôles de preuve : son principe doit être approuvé avant d'être codé,
puis consigné dans ADR-093 et la Story.

## 3 bis. Résultats de la répétition locale (2026-12-23)

Installation jetable : cinq vrais conteneurs V109, archives Operations authentiques jusqu'à ops-31,
comptes et projets synthétiques, aucun port publié. Elle a été supprimée ensuite.

**Avec ops-31 telle que publiée, aucun propriétaire ne peut être ajouté.** L'inscription de
l'opérateur fonctionne, puis l'ajout s'arrête toujours sur D-4. La suite a été jouée avec un
contournement propre au harnais : la seule lecture bloquée était envoyée directement à la même base.

| # | Défaut | Effet | Preuve |
|---|---|---|---|
| D-4 | Avant le plan, l'outil lit l'état de la baseline avec `compose.sh exec`. Le garde-fou refuse cette commande tant que l'ancienne bascule n'est pas close. L'outil affiche « prospective baseline state is malformed ». | Bloquant : ajout impossible. La source réelle porte le même type de journal, donc le même refus est attendu. | Message du garde-fou relevé ; l'ajout aboutit dès que cette lecture passe. |
| D-5 | L'outil impose à l'inscription l'identifiant de l'ancienne bascule. Après une révocation, Core rejoue la ligne révoquée. | Fausse réussite : code 0, mais aucun opérateur actif. Réinscription impossible. | Reproduit, sans contournement. |
| D-6 | Le même identifiant sert à l'autorisation, et Core le veut unique. | Une autorisation révoquée ou expirée interdit tout nouvel essai. | Reproduit après une révocation correcte ; refus `ownership_recovery_authorizations_operation_id_key` lu dans PostgreSQL. |
| D-7 | Si `apply` est coupé avant Core, l'outil demande de révoquer l'autorisation, mais le garde-fou réserve cette commande au mode `revoke-authorization`. | La révocation proposée échoue toujours. La commande séparée fonctionne. | Reproduit ; règle lue dans `maintenance.py`. |

Vérifications réussies :

- Sans contournement : e-mail non vérifié refusé ; opérateur inscrit et révocable ; services sains après la sauvegarde à froid.
- Avec contournement de D-4 : une seule ligne `PROJECT_OWNER` ajoutée, anciennes lignes identiques ; accès 200 au projet choisi, 404 à l'autre ; aucun accès gagné par l'opérateur ; mauvaise confirmation finale sans effet ; réponse perdue réconciliée ; outil tué après Core puis `reconcile` à `APPLIED` ; aucun jeton conservé. Une même personne peut être opérateur et propriétaire.

Durées mesurées sur ces petites données : inscription 86 s avec 2 connexions, ajout 120 s avec
6 connexions. La sauvegarde à froid en représente environ 65 à 80 s.

**Correction fusionnée le 2026-12-23 avec D-1 à D-3 (PR 433, `main` à `155651a4`)** (outillage Operations seulement, sans nouvelle image Core) :

- D-4 : une installation sans bascule libérée ne peut pas avoir de baseline ; l'outil n'interroge plus la base.
- D-5 et D-6 : `enroll`, `apply` et `revoke-operator` exigent un nouvel identifiant, `--recovery-operation-id`. Il faut le conserver pour `reconcile`. Un identifiant déjà utilisé est refusé avant l'arrêt des services.
- D-5 touchait aussi la révocation d'opérateur : l'outil vérifie maintenant l'état réel après chaque inscription ou révocation.
- D-7 : `revoke-authorization` est autorisé pendant `additive-apply`.

**Répétition rejouée sans contournement : tous les scénarios réussissent.** Au premier passage, deux contrôles ont
échoué parce que le harnais exécutait encore l'ancien garde-fou dans les scripts shell. Après correction du harnais,
les étapes concernées ont été rejouées et ont réussi.

Limite : les sources corrigées étaient exécutées à la place des fichiers d'ops-31. La future version signée devra
être rejouée telle que publiée.

**À vérifier avant B1 et C1 :** cette machine n'a plus de plage réseau Docker prédéfinie libre
(197 réseaux `ops6-net-*`, non créés par cette répétition et non supprimés). La création du réseau
de la destination pourrait échouer.

## 3 ter. Préparation locale d'ops-32 (2026-12-23)

Rien n'est commité ni publié. Le seul changement du dépôt est l'épinglage d'ops-31 dans
`tools/operations/authenticated-bootstrap-predecessors.json`, dans la copie de travail `/tmp/hdil13-owner`.

- La vraie signature d'ops-31 est acceptée avec cet épinglage.
- Deux constructions donnent la même archive. Hors manifeste, seuls `deploy.py`, `fresh_cutover.py` et `maintenance.py` diffèrent d'ops-31, et ils sont identiques à `main`.
- Le contrôle de prépublication réussit : la vraie ops-31 installe ops-32, avec les deux mêmes cibles, V109 et V111.
- Route prévue : ops-30, ops-31 et ops-32 installées, puis rattachement ops-15 → ops-16 lancé depuis ops-32. La chaîne de 11 versions est acceptée avant bascule, après bascule et après mise à jour. Sans la preuve du passage ops-31 → ops-32, le rattachement est refusé.
- 1 329 exécutions de tests d'outillage et `integrity.sh` réussissent.

Limites : la signature d'ops-32 est simulée, car elle n'existera qu'à la publication. Docker et l'activation V109
sont simulés dans le test de chaîne. Les empreintes locales sont provisoires : elles changeront avec le commit
de `main` qui servira à publier.

## 3 quater. Répétition A4 : lanceur Desktop et lecture documentaire (2026-12-23)

Installation jetable supprimée ensuite : cinq vrais conteneurs V109, ops-16 à ops-32 installées par les vrais
gestionnaires, vrai client Keycloak, vrai JAR signé et client MCP de test. ops-32 a tourné telle que construite.
L'état « basculé » était synthétique : la bascule elle-même n'a pas été rejouée ici.

**A4 échoue : Desktop démarre, mais Core lui refuse tous les projets.**

| # | Défaut | Effet | Preuve |
|---|---|---|---|
| D-8 | Depuis `27300dec` (2026-12-16), `CoreProjectAuthorizationService.isAuthorized` rejette tout agent portant un identifiant technique, y voyant une délégation incomplète. Or Core en attribue toujours un à l'agent MCP. | **Bloquant.** Les projets autorisés répondent 404. V109, V111 et `main` sont concernés. Un nouveau candidat applicatif est nécessaire. | Refus reproduit ; classes extraites de l'image V109 : accepté sans identifiant technique, refusé avec. Les tests unitaires n'utilisent que le premier cas. |
| D-9 | Au démarrage, le lanceur prend un verrou exclusif, puis un verrou partagé. | Deux démarrages simultanés : l'un est refusé. Durée estimée de la fenêtre : 20 à 25 s. | Reproduit à 0 s et à 3 s d'écart ; cause « maintenance is busy ». |
| D-10 | `REPOSITORY_OBSERVATION_ENABLED=false` n'arrête pas le détecteur : une autre configuration active la planification. | Core consulte et synchronise le dépôt malgré le réglage. | Observé dans les journaux de V109 et lu dans le code. |

La délégation humaine ne contourne pas D-8 : le lanceur ne la transmet pas. Autre défaut lu dans le code, non reproduit :
avec plusieurs clients MCP déclarés, Core enregistre leur liste entière comme acteur de la délégation, qui serait refusée ensuite.

Vérifications réussies :

- Démarrage : initialisation, 38 outils, JAR V109 exact ; réglages ambiants (JAR, adresse, mode) ignorés.
- Refus : autre version Operations, client inconnu, mauvais secret, secret lisible par d'autres ou lien, maintenance en cours, JAR altéré, Core arrêté. Aucun secret affiché.
- Durée de vie : jeton renouvelé après 5 minutes, redémarrage de Core supporté, aucun serveur orphelin, maintenance possible pendant une session.
- Lecture stricte avec un propriétaire humain, directement puis à travers le JAR : révision exacte acceptée, autre révision et autre projet refusés. Le JAR était alors lancé sans le lanceur, avec le jeton du propriétaire.
- Espace documentaire : Core l'a préparé lui-même en `HEAD` détaché, depuis un dépôt local. L'accès à GitHub n'a pas été testé.

Durée de démarrage : 10 à 11 s avec des vérifications de signature mises en cache, auxquelles s'ajoutent 13 à 14 s
pour les dix vraies vérifications, mesurées à part. Un refus n'affiche jamais sa cause, ce qui rendra un dépannage difficile.

Non vérifié : la vraie application Claude Desktop, et le lanceur après la mise à jour vers V111.

**Conséquences pour le plan :**

- D4 ne peut pas réussir sur V109 : les preuves Desktop doivent suivre la mise à jour vers un candidat corrigé.
- Ce candidat remplace V111 comme cible. ops-32 doit donc être reconstruite avec sa vraie empreinte avant d'être publiée.
- AC34 a été acceptée avec le candidat V111 actuel : il faut décider si le nouveau candidat impose de rejouer cette répétition.

## 3 quinquies. A4 rejouée avec les corrections (2026-12-23)

**A4 réussit avec les corrections locales de D-8, D-9 et D-10.** Rien n'est commité, publié ni installé.

| # | Correction | Vérification |
|---|---|---|
| D-8 | Un identifiant technique seul n'est plus pris pour une délégation, uniquement pour l'agent configuré et sur ses projets. Délégations incomplètes et autres agents restent refusés. | Par le vrai lanceur, l'agent lit `devlog-ai` à la révision exacte ; autre révision et projet `unrelated` refusés. |
| D-9 | Le contrôle préalable prend un verrou partagé ; la maintenance garde son verrou exclusif. | Deux démarrages à 0 s et à 3 s d'écart réussissent ; maintenance en cours : toujours refusé. |
| D-10 | Le réglage retire le détecteur lui-même. | Core actif 6 min 30, réglage à `false` : aucune trace du détecteur, aucun travail de synchronisation. |

- Tests : backend 2 443 (0 échec, 5 ignorés), outillage 1 322 réussis. Les anciens totaux comptaient 8 tests en double (1 329 au lieu de 1 321).
- ops-32 reconstruite deux fois à l'identique (archive `3c445711…`), porte de prépublication et contrôle d'intégrité réussis. Signature simulée.
- Aussi vérifiés : refus du lanceur, JAR altéré, arrêt brutal, redémarrage de Core, renouvellement du jeton, aucun secret dans les journaux du lanceur.

Limites :

- L'image V109 signée ne contient pas les corrections. Core tournait avec son archive V109, dont seules les deux classes corrigées étaient remplacées. Un candidat construit et signé reste à éprouver.
- État « basculé » synthétique ; vraie application Claude Desktop et lanceur après mise à jour non testés.

**Constat nouveau, non corrigé (D-11).** `sync_project_history` a répondu « DevLog backend is unavailable » sur les
1 316 commits du dépôt : le proxy du frontend coupe à 60 s (504). Core a pourtant terminé l'import, et la lecture stricte a
fonctionné ensuite. Mesuré avec une mémoire limitée ; la durée réelle peut différer. Ce n'est pas bloquant, mais D6 doit
vérifier le résultat plutôt que se fier à cette réponse.

## 3 sexies. Nouveau candidat éprouvé en local (2026-12-23)

Les corrections sont dans `main` (`a9be74a0`, PR 434). Un candidat a été construit localement depuis ce commit avec
la recette du workflow. **Rien n'est publié.** Tout a tourné sur un démon Docker jetable, supprimé depuis, avec un registre
local répondant à la place de `ghcr.io`. Les images V109 et du candidat étaient donc celles attendues, sans classe remplacée.

- **Outil de mise à jour du workflow** (`candidate_upgrade.py`), V109 → candidat : réussi.
- **ops-32 d'essai** ciblant ce candidat à la place de V111 : deux constructions identiques, porte de prépublication réussie.
- **Vraie commande `development-update`** sur une installation V109 permanente : réussie en 144 s, sauvegarde vérifiée,
  migrations 110 et 111, projets, droits et sources conservés, onze transitions Operations encore reconnues ensuite.
- **Lanceur après la mise à jour** (jamais testé auparavant) : lecture stricte à la révision exacte, autre projet et autre
  révision refusés, deux démarrages simultanés, refus, redémarrage de Core et renouvellement du jeton réussis.
- **D-10** : aucune trace du détecteur dans le nouveau Core. Il termine en revanche les synchronisations déjà mises en file par V109.

Comparaison avec le candidat V111 publié :

| Élément | Différence |
|---|---|
| Core | Les deux classes corrigées seulement |
| MCP, frontend | Contenu identique |
| AI Engine | Métadonnées de construction seulement |
| Migrations, configuration, secrets, infrastructure | Identiques |
| Outils d'installation embarqués | Corrections déjà fusionnées depuis V111 |

**Conséquence pour AC34 (recommandation) :** ces écarts ne remettent pas en cause son acceptation. Une seule répétition CI reste
utile après la publication du candidat et d'ops-32, avant l'installation réelle : elle seule combine vraie bascule, mise à
jour et baseline avec les versions définitives.

Limites : signatures du candidat et d'ops-32 simulées, état après bascule synthétique, baseline non établie, application Claude
Desktop non utilisée. Les empreintes locales ne sont pas définitives : la CI en produira d'autres, et ops-32 devra être reconstruite.

## 3 septies. Candidat publié et ops-32 prête (2026-12-23)

Le candidat Development est **publié**, dès la première tentative (exécution 51330889651, source `a9be74a0`) :

| Identité | Valeur |
|---|---|
| Version | `v0.0.0-dev.51330889651` |
| Manifeste du candidat | `e9641409c1228ae0162bf231f518265dd06551ccb1191003bed68e0e1d75d694` |
| Manifeste de version | `1054fa601bd40000ea4e555150435251a5af8384a545dafb483e2ad06cd84876` |
| Prédécesseur | V109, `b0a580e6…` |

Ses vraies signatures sont acceptées. Son contenu ne diffère de V111 que comme prévu en 3 sexies.

**ops-32 est prête en local, non publiée.** Elle cible V109 et ce candidat, et remplace ops-31. Deux constructions depuis
`a9be74a0` sont identiques, porte de prépublication réussie : archive `3a779951…`, manifeste `ef096915…`.

La mise à jour et les contrôles du lanceur ont été rejoués avec les images publiées et les vraies signatures du candidat :
tous réussis (mise à jour en 100 s). Seule la signature d'ops-32 restait simulée. Le renouvellement du jeton n'a été mesuré
qu'avec le candidat local équivalent.

**Constat nouveau, non corrigé (D-12).** Un import manuel d'historique lancé pendant la synchronisation automatique de la
même source échoue avec une erreur interne de Core. La base refuse le doublon et l'autre import se termine : aucune
perte. Lors de l'installation réelle, attendre la fin des synchronisations en file avant d'en lancer une à la main.

## 3 octies. ops-32 publiée (2026-12-23)

ops-32 est **publiée en mode Development** dès la première tentative (exécution 51339630879, source `a9be74a0`), sans tag ni
release permanente. A5 est terminée.

| Identité | Valeur |
|---|---|
| Manifeste | `a20624c2b2371e347b10287198c8a50fd0c7a0f81d94ba48f7897aad3f00161b` |
| Archive | `b5a0678f734185b90c82b9e32879f2da46949c46d8634a0f5b65398c3ccb38b2` |
| Attestation | `99350c5851b15d57d0935517f68c3543a375e541d382739bf5af924ba78ed7b7` |

- Sa vraie signature est acceptée, et elle est ajoutée à l'archive locale. L'artefact CI expire le 6 janvier 2027 à 13 h 07 UTC.
- Elle n'est pas identique à l'archive éprouvée : les empreintes `3a779951…` et `ef096915…` de 3 septies sont périmées. Le code est
  le même ; seul le manifeste change, car la construction locale omettait les deux prédécesseurs historiques rc.19 et rc.20,
  déjà présents dans ops-31. Avec eux, la construction locale reproduit l'archive publiée octet pour octet.
- A6 est faite : voir 3 nonies.

## 3 nonies. Répétition complète en CI avec ops-32 (2026-12-23)

**A6 réussie dès la première tentative**, en 27 minutes : exécution 51342481483, commit `46991f9d` de la branche AC34. Elle n'utilise
que des versions publiées, sur une machine jetable. Rien n'a été publié, et aucun jeton ni clé n'a été trouvé dans le journal.

- ops-30, ops-31 et ops-32 s'installent à la suite sur la source V109, avant la bascule.
- Après la bascule, ops-32 met à jour V109 vers le candidat `e9641409…`. La continuité couvre 11 transitions.
- ops-32 établit la baseline `1a752dee-866c-4901-8216-9342b77f0f9c`, avec trois vraies connexions et deux confirmations, puis la
  relit. Core contient une baseline et aucune succession.

**Non couvert par cette exécution :**

- La succession après baseline : aucune version publiée ne suit ops-32. Elle est prouvée d'ops-30 vers ops-31 avec l'ancien candidat.
- Le rattachement rétroactif ops-15 → ops-16 (B4), l'ajout du propriétaire (B5 et B6), le lanceur Desktop et la lecture documentaire :
  répétés seulement en local, avec des données synthétiques.

La phase A est terminée, sans consulter ni modifier d'installation réelle.

## 3 decies. Relevé B1 de l'installation réelle (2026-12-23)

Relevé en lecture seule de `devlog-cda8c6278d8748ec`, avec les fonctions de contrôle d'ops-32. Aucun service arrêté ; aucun fichier
de l'installation modifié (liste, tailles et dates comparées avant et après pendant ces contrôles).

| Contrôle | Résultat |
|---|---|
| Version Operations et application | ops-23 ; V109 (`b0a580e6…`), reçue par l'activation du 19 décembre |
| Services | 5 sur 5 sains, aucun redémarrage ; mêmes conteneurs qu'à l'activation V109 |
| Volumes | Les 4 volumes sont ceux du relevé d'avant bascule ; aucun autre conteneur ne les utilise |
| Reçus d'activation | Identiques entre eux et conformes à l'empreinte `22127081…` inscrite dans ops-32 |
| Chaîne Operations | ops-17 à ops-23 : journaux complets, vraies signatures acceptées. ops-15 → ops-16 : journal absent, comme prévu |
| Archives ops-15 et ops-16 | Signatures et inventaires conformes ; prêtes pour B4 |
| Bascule échouée du 13 décembre | Résolue ; aucune liaison, désignation ni rattachement existant |
| Espace | 62 Gio libres ; environ 1,6 Go de volumes |
| Réseau Docker | Aucune plage par défaut libre (0 sur 31) : aurait bloqué la bascule ; réglé, voir ci-dessous |

**Réseaux Docker : réglé le même jour.** 217 réseaux vides `ops6-net-*` venaient de `test_installation_identity.py` : la base de test
était encore connectée quand le test supprimait son réseau, et l'échec était ignoré. Après votre accord, ils ont été supprimés, chacun
vérifié sans conteneur actif ni arrêté. 22 plages par défaut sur 31 sont maintenant libres. Le test déconnecte la base avant la suppression
et échoue si le réseau reste. Suite `tools/standalone` : 893 tests réussis, aucune ressource Docker laissée. Cette correction est
fusionnée dans `main` (pull request 435).

**Non contrôlé :**

- l'empreinte des migrations, qui demande une requête dans la base : B4 la vérifie et refuse si elle diffère ;
- l'empreinte de configuration, qui lit les secrets ;
- l'état du compte humain et du client Keycloak (B5, D3).

**Clé privée des sauvegardes : retrouvée** à `~/devlog-recovery.agekey` (accès réservé au propriétaire). Sa clé publique, lue dans son commentaire,
est celle de l'installation ; le déchiffrement ci-dessous le prouve. Aucune copie connue ailleurs.

**Sauvegarde du 19 décembre vérifiée** avec l'outil d'ops-23 : déchiffrement complet, 346 éléments, identifiant
`386fabce-a727-4470-b141-14154135d78c` (celui du reçu d'activation V109), application rc.23. Empreinte du fichier chiffré :
`d25082e362b87f58491957bf24c136bc2249a2e4dd57e23d836e165f031e3e84`. La restauration elle-même n'a pas été essayée. Elle est
aussi copiée sur le disque externe `sda1`, dossier `devlog-backups`, et relue depuis ce disque avec la même empreinte. B2 est terminée.

La dernière sauvegarde date du 19 décembre, avant V109 : il en faut une nouvelle avant toute modification des données (B5). Claude Desktop déclare déjà une entrée `devlog`, vers un
ancien script : D5 devra la remplacer.

**B2 ne peut pas se faire comme prévu (constat du 2026-12-23).** `backup.sh` seul refuserait, avant d'arrêter les services :
le garde-fou `backup-guard` bloque toute sauvegarde indépendante tant que le journal de la bascule échouée du 13 décembre existe,
même résolue. C'est vrai pour ops-23 et ops-32. Constat établi par lecture du code et de l'état du journal, sans lancer la commande.
`enroll` (B5) et `apply` (B6) sont autorisés et font chacun leur sauvegarde à froid vérifiée avant de modifier la base. B3 et B4
n'ajoutent que des fichiers. Recommandation : garder ops-32 et ne pas publier une version pour ce seul point.

## 3 undecies. B3 : ops-30 à ops-32 installées sur l'installation réelle (2026-12-23)

Accord : « Oui, installe-les ». ops-30, ops-31 puis ops-32 installées entre 15 h 30 et 15 h 31, chacune du premier coup, par la version
précédente et avec sa vraie signature. ops-32 (`a20624c2…`) est active.

- Les trois journaux sont complets, avec le même état d'exécution avant et après.
- V109, les 5 conteneurs, les 4 volumes et tous les fichiers hors Operations sont inchangés. Aucun service arrêté.
- Contrôle final avec ops-32 installée : chaîne continue d'ops-32 à ops-16, 23 inventaires conformes.
- Le rattachement ops-15 → ops-16 (B4) n'est pas fait. Journal : `~/devlog-standalone/logs/hdil13-b3-20261223.log`.

## 3 duodecies. B4 : preuve écrite, contrôle final refusé (2026-12-23)

La commande a été lancée et confirmée par l'opérateur humain. Tous les contrôles préalables ont réussi, dont l'empreinte des migrations
`15f1b760…`. La preuve a été écrite (`RECONCILED`), puis l'outil s'est arrêté avec le code 1 :
`retrospective record names different application artifacts`. Services, conteneurs, V109 et données inchangés.

**D-13.** À l'écriture, l'outil enregistre les images réellement utilisées (`devlog-ai-development-*`). À la relecture, il les compare
aux noms du manifeste interne (`devlog-ai-release-*`). Les empreintes sont identiques, seuls les noms diffèrent : pour un candidat
Development, la relecture échoue donc toujours. Les tests et la répétition locale utilisaient les mêmes noms des deux côtés.

- Relancer la commande avec ops-32 donnerait le même refus. La preuve ne doit être ni supprimée ni modifiée.
- Simulation en mémoire, sans écriture, sur la vraie installation : si la relecture utilise les noms Development, la chaîne complète
  est acceptée (11 maillons, jusqu'à ops-15). La preuve existante est donc bonne ; seule la relecture est à corriger.
- B5, B6 et la bascule sont bloqués avec ops-32, car ils exigent cette chaîne. Une version suivante peut s'installer sans elle.

**D-13 corrigé et fusionné dans `main` (`e7bf4b6b`, PR 436).** La relecture prend les noms d'images dans le
candidat signé, après avoir vérifié que les empreintes sont celles du manifeste interne. Les deux jeux de tests concernés utilisent
maintenant des noms différents, comme en réalité ; ils échouent sur l'ancien code. Suites d'outillage réussies.

**Contrôles préalables passés sur l'état réel**, avec le vrai ops-32 installé et la seule fonction corrigée remplacée en mémoire :
chaîne complète et source V109, source exigée par `enroll`, `plan`, `apply` et `reconcile`, identité des conteneurs, préflight de
bascule (`PASS`). Aucun fichier modifié. Ont été remplacés par des valeurs supposées ou déjà prouvées : l'empreinte de base (prouvée par
B4), l'empreinte de configuration, le préflight de sauvegarde et la taille des volumes. Restent non essayés sur les données réelles :
le compte humain, la sauvegarde à froid, les commandes de Core et la bascule elle-même.

**Durée à prévoir.** Une vérification de la source prend environ 85 s ici, contre quelques secondes en répétition, où la signature était
simulée. Dans `apply`, elle a lieu entre les connexions et l'usage des jetons, valables 5 minutes au plus : enchaîner les deux
connexions sans pause. Un dépassement serait un refus sans modification.

## 3 terdecies. ops-33 préparée en local (2026-12-23)

Préparation faite avant publication (voir 3 quaterdecies). Branche `hdil13-ops33-predecessor` : ops-32 déclarée comme prédécesseur, ADR-093 et Story.

- **Construction :** deux archives identiques, porte de prépublication réussie. Témoin : la même recette reproduit l'ops-32 publiée à
  l'octet près. Seuls `deploy.py` et le manifeste changent entre ops-32 et ops-33. Archive d'essai `487112d0…`, manifeste `2d984335…` ;
  ces empreintes changeront à la publication, car le manifeste contient le commit source.
- **Répétition** sur une copie jetable des pièces de l'installation, sans secrets ni configuration, montée au chemin réel dans un espace isolé,
  avec Docker limité à la lecture :

| Étape | Résultat |
|---|---|
| Commande B4 avec la vraie ops-32 | Même refus que sur l'installation réelle |
| Installation d'ops-33 par ops-32 | Réussie |
| Même commande B4 avec ops-33 | `ALREADY_RECONCILED`, preuve identique à l'octet près |
| Preuve écrite de zéro par ops-33, puis relue | Réussie |
| Chaîne complète | 12 maillons |
| Contrôles de source V109 exigés par `enroll`, `apply` et la bascule | Réussis |

- Simulés : la signature d'ops-33, l'empreinte des migrations (prouvée par B4) et celle de la configuration. L'installation réelle est inchangée.
- **Suite :** PR de la déclaration, publication d'ops-33, installation réelle, puis relance de la commande B4, qui doit répondre `ALREADY_RECONCILED`.

## 3 quaterdecies. ops-33 publiée (2026-12-23)

ops-33 est **publiée en mode Development** dès la première tentative (exécution 51370858922, source `ee9a6aef`, PR 437 fusionnée),
sans tag ni release permanente.

| Identité | Valeur |
|---|---|
| Manifeste | `8e20109b197059689fa0a3dc875ff64b82ef0b0a4c409ba02ee02342f65ba175` |
| Archive | `9821e0f47a51f7f48d1f044228a77f392f1d9bdfa86468b0dd7d1b6f40a7b996` |
| Attestation | `dd5e234a6dd8b8f297270331b7a1482950aa9f2006222331291db75c4f36778e` |

- Identique à l'octet près à la construction locale faite depuis le même commit. Sa vraie signature est acceptée. Seul le commit source la distingue de
  l'archive répétée en 3 terdecies.
- Ajoutée à l'archive locale. L'artefact CI expire le 6 janvier 2027 à 15 h 38 UTC.

**Installée sur l'installation réelle** le 2026-12-23 à 16 h 41, par ops-32 (code 0). ops-33 est active, son journal est `SUCCEEDED`. Conteneurs, volumes, V109 et
preuve B4 identiques ; seuls le sélecteur et le verrou ont changé, plus les fichiers d'ops-33. Avec les vraies signatures, la chaîne complète est
acceptée (12 maillons, 32 s), y compris la preuve B4. Journal : `~/devlog-standalone/logs/hdil13-ops33-20261223.log`.
**B4 est terminée.** L'opérateur humain a relancé et confirmé la commande avec ops-33 : `ALREADY_RECONCILED`, preuve inchangée. Un premier essai avait
été refusé sans rien écrire, car la phrase saisie ne correspondait pas. La source est prête pour B5.

## 3 quindecies. Préparation de B5 et B6 : assistant dans le terminal (2026-12-23)

**Rien n'est lancé sur l'installation réelle.** Décision de l'utilisateur : son propre compte est à la fois opérateur et futur propriétaire (décision 3 de la section 6).

**Assistant.** `tools/standalone/owner_assistant.py` remplace la console Keycloak et la copie manuelle des jetons. Il lance la commande Operations sélectionnée,
sans la modifier, et ne fait pas partie du paquet Operations : aucune nouvelle version n'est nécessaire. Fusionné dans `main` par la
[PR 438](https://github.com/Hopeful117/devlog-ai/pull/438) (`9ac59ba1`).

```text
python3 -B tools/standalone/owner_assistant.py enroll
  --root /home/ludo/devlog-standalone/target-rc19-0297 --recovery-identity /home/ludo/devlog-recovery.agekey --backups /home/ludo/devlog-standalone/backups
```

`grant`, avec les mêmes options, couvre B6. Un agent peut l'ouvrir dans un terminal ; les réponses et le mot de passe restent à l'utilisateur.

- Il propose le compte humain, enregistre le courriel vérifié après un « oui », et teste la connexion avant tout arrêt de service.
- Chaque confirmation de l'outil devient une question oui/non. Toute phrase différente de celle attendue est refusée.
- Le mot de passe est saisi masqué : une fois au test, puis une fois par paire de preuves (deux saisies pour B5, quatre pour B6). Chaque paire reste
  faite de deux connexions complètes et distinctes, mais **une seule saisie couvre les deux**.
- Il lit le mot de passe administrateur Keycloak de l'installation, sans l'afficher, pour le seul courriel. Il ne lit pas la clé age.

**Répétition locale**, installation jetable V109 avec ops-33, réseau coupé, données synthétiques, terminal piloté par script :

| Cas | Résultat |
|---|---|
| Refus du courriel ; mauvais mot de passe puis refus de l'arrêt | Aucune inscription, services jamais arrêtés |
| Inscription (`enroll`) | Réussie en 95 s, droits inchangés |
| Attribution (`grant`) refusée après lecture du plan | Aucun droit ajouté, services sains |
| Attribution complète | Réussie en 107 s, un seul droit ajouté, projet choisi 200, autre projet 404 |

Aucun secret trouvé à l'écran, dans les journaux ou dans les arguments des processus. Trois essais intermédiaires ont échoué avant tout arrêt de service :
l'environnement de répétition masquait le propriétaire de `age`, puis ne contenait pas `docker compose`. Seul cet environnement a été corrigé.

**Tests :** 1 341 tests d'outillage réussis (dont 18 pour l'assistant, 2 ignorés), `integrity.sh` réussi.

**Limites :** une seule personne pour les deux rôles ; pas de second facteur ; pas de protection contre un programme malveillant dans la même session Linux.
La reprise (`reconcile`) n'est pas couverte par l'assistant : l'identifiant affiché est à conserver. Volumes réels d'environ 1,6 Go : la durée d'arrêt sera plus longue
et n'est pas mesurée.

### Premier essai réel de B5 (2026-12-23) : arrêté à la première étape

Keycloak a répondu `user_not_found` pour `devlog-technical-admin`. Ce compte n'existe que sur une installation neuve : la migration a conservé l'ancien
administrateur de `master`. Rien n'a changé : fichiers, conteneurs et volumes identiques au relevé précédent, aucun service arrêté, aucune sauvegarde créée.
La répétition, faite sur une installation neuve, ne pouvait pas révéler ce cas.

**Correction ([PR 439](https://github.com/Hopeful117/devlog-ai/pull/439), fusionnée, `ac3b6eef`) :** si le compte prévu est refusé, l'assistant demande le nom de l'administrateur
(`admin` proposé) et son mot de passe en saisie masquée, trois essais au plus. Aucun autre compte n'est essayé sans l'utilisateur.

**Répétition :** installation jetable remise à l'état d'avant inscription, `devlog-technical-admin` supprimé, `admin` avec un autre mot de passe. Une saisie erronée,
puis inscription réussie en 82 s ; droits et volumes inchangés, services sains, aucun secret trouvé. L'attribution (`grant`) utilise la même étape mais n'a pas été rejouée.

**À vérifier par l'utilisateur :** l'ancien Compose donnait `admin` / `admin` par défaut ; à remplacer si ce mot de passe n'a jamais été changé.

### B5 réussi (2026-12-23)

L'utilisateur a relancé l'assistant et répondu lui-même à chaque question.

- **Inscription :** `99551f4c-f21c-4da7-926d-9953681d99bb`, enregistrée à 18:10:36 UTC ; preuve ajoutée dans `.identity-convergence/`.
- **Courriel :** il était déjà vérifié ; rien n'a été modifié dans Keycloak. Les documents se trompaient sur ce point.
- **Sauvegarde :** `devlog-cda8c6278d8748ec-enroll-20261223-185520.age`, 1,69 Go, vérifiée par l'outil, empreinte `d76c0b5189cec604b1c38fba52c4c67683f5ccda97d744d73000e60145f9e5ea` recalculée à l'identique.
- **Après :** cinq services sains, mêmes conteneurs, images et volumes. Fichiers : une preuve ajoutée, verrou de maintenance mis à jour, rien d'autre.
- **Durées :** 916 s au total, temps de réponse compris ; services arrêtés environ 4 min 20 (18:00:51 à 18:05:11 UTC).

**Pour B6 :** les contrôles entre la connexion et l'usage du jeton doivent tenir en 5 minutes, ceux entre l'autorisation et l'ajout en 10 minutes. Un dépassement
avant l'autorisation ne change rien ; après, l'outil propose d'annuler l'autorisation inutilisée. Durée de ces contrôles estimée à environ 2 minutes, non mesurée à cette étape.

### B6 et B7 réussis (2026-12-23)

L'utilisateur a répondu lui-même à chaque question et choisi `devlog-ai` (`f3d56247-aada-4a76-982b-e6802c0b309c`).

- **Ajout :** opération `bdd35f72-2f1e-41e4-92a9-3845a2dffe46`, droit `22bbfcbc-9361-453f-ad88-660867d58aab`, plan `39970ad0bcfd2f821dbf934c570dcdbf9dfdfe78652ce299f36ad3893fc386e9`.
- **Preuves :** trois ajoutées (intention 18:29:38, autorisation 18:32:05, ajout 18:34:16 UTC). L'autorisation courait jusqu'à 18:42:05.
- **Sauvegarde :** `devlog-cda8c6278d8748ec-grant-20261223-191738.age`, 1,69 Go, empreinte `493ea6a565aa5a9010c7fcea402bc39556260f2c205aaf3ca0feb36949510dcc` recalculée à l'identique.
- **Accès constaté par Core, avec la connexion de l'utilisateur :** `devlog-ai` 200, les dix autres projets 404.
- **Après :** cinq services sains, mêmes conteneurs, images et volumes ; seuls ajouts de fichiers : les trois preuves.
- **Durées :** 984 s au total, temps de réponse compris ; services arrêtés environ 4 min 30 (18:22:16 à 18:26:46 UTC).

**B7 : anciens droits conservés.** Lecture seule de la base, autorisée par l'utilisateur, sans arrêt de service. `devlog-ai` compte 7 droits : les 6 anciens et celui ajouté.
Sans la ligne ajoutée, l'empreinte recalculée avec la formule de la version installée (`2bdb648e`) est exactement celle du plan approuvé : identifiants, personnes et rôles
des 6 anciennes lignes sont donc inchangés. Contrôles négatifs : une ligne retirée ou un rôle modifié change l'empreinte. L'autorisation est consommée et un seul changement est enregistré.
Cette preuve ne porte pas sur les droits des autres projets (2 lignes, comptées seulement).

**AC35 acceptée par l'utilisateur le 2026-12-23**, sur la base de ces preuves. AC36 reste ouverte ; la bascule n'est pas autorisée par cette acceptation.

## 3 sexdecies. C1 : contrôle préalable à la bascule (2026-12-23)

`fresh-cutover preflight`, lancé avec ops-33 sur l'installation réelle : **`PASS`** en 127 s, signatures réelles comprises. Fichiers, conteneurs et volumes identiques avant et après.

| Point | Constat |
|---|---|
| Source | `devlog-cda8c6278d8748ec`, V109, cinq services sains, ancienne opération du 13 décembre résolue |
| Volumes | 1,61 Go ; minimum exigé pour la bascule 5,90 Go ; 55 Go libres (disque plein à 88 %) |
| Mémoire | 4,1 Gio disponibles, 2 Gio exigés au démarrage de la destination |
| Ports | 18092 et 18084 tenus par la source seule |
| Réseau Docker | 22 plages par défaut libres sur 31 (non vérifié par `preflight`) |
| Sauvegarde proposée | `/home/ludo/devlog-standalone/backups/hdil13-c2-source-20261223.age` (absente) |
| Destination proposée | `/home/ludo/devlog-standalone/permanent` (absente, non créée) |

**Ce que C2 demande.** `fresh-cutover run` attend la recopie d'une longue phrase, puis l'UUID du compte, un projet autorisé, un projet refusé, et une connexion par navigateur
à terminer en 5 minutes. Un échec après l'arrêt laisse la source arrêtée : il faut alors `recover-source`, avec les empreintes des quatre volumes.

**Arrêt.** DevLog reste indisponible du début de C2 à la fin de C4, revue C3 comprise : les deux installations sont arrêtées entre C2 et C4. Mesuré ici : environ 4 min pour
arrêter et sauvegarder. Reconstruction et validation à cette taille : non mesurées. Estimation prudente : 30 à 60 min.

**Recommandation :** étendre l'assistant à C2, C4 et à la reprise de la source, puis répéter la bascule et un échec suivi d'une reprise en local, avant C2. Voir D-14 ci-dessous : une correction de l'outil est nécessaire d'abord.

## 3 septdecies. D-14 : pas de retour arrière après la sauvegarde de C2 (2026-12-23)

**C2 ne doit pas être lancé avec ops-33** (ops-34 est installée depuis, voir 3 novodecies). Trouvé en préparant l'extension de l'assistant, puis reproduit avec le vrai outil sur l'installation jetable.

| Moment de l'échec ou du refus | Retour à la source avec ops-33 |
|---|---|
| Avant l'arrêt de la source | Oui (`reconcile-pre-fence`) |
| Après l'arrêt, avant l'archive de sauvegarde | Oui (`recover-source`) |
| Sauvegarde créée, reconstruction ou validation en échec | **Non** |
| Validation réussie, puis refus lors de la revue C3 | **Non** (lu dans le code, non rejoué) |

`recover-source` exige que `SOURCE_FENCED` soit la dernière étape et que ni la sauvegarde ni la destination n'existent. Une nouvelle bascule est refusée, car le journal reste
ouvert, et `compose.sh` refuse tout démarrage ordinaire. Un simple projet mal saisi ou une connexion trop lente à la validation suffirait. Les données resteraient intactes
(volumes de la source et sauvegarde vérifiée), mais DevLog resterait arrêté jusqu'à une nouvelle version Operations.

**Reproduction :** échec à `TARGET_VALIDATED` 98 s après le lancement. `recover-source`, `diagnose-source-recovery`, une nouvelle bascule et un démarrage ordinaire ont tous
été refusés, même après avoir déplacé la sauvegarde et la destination et supprimé les ressources Docker reconstruites. L'échec déclencheur (fichier `.active-release` en 664)
venait de la préparation de la copie ; il est en 600 sur l'installation réelle.

**Correction proposée (ops-34), à approuver :** étendre `recover-source` à tout arrêt antérieur à la frontière d'écriture (C4), y compris un refus en C3. Conditions : source inchangée depuis son arrêt,
destination prouvée arrêtée et jamais ouverte aux écritures. La sauvegarde et la destination sont conservées, et l'abandon est enregistré d'abord, pour que cette
destination ne puisse plus jamais être activée. Aucun retour après C4, comme prévu. L'extension de l'assistant est décrite plus bas.

### D-14 corrigé et répété en local (2026-12-23)

Correction approuvée et fusionnée ([PR 441](https://github.com/Hopeful117/devlog-ai/pull/441), `8172ca8e`). Elle n'est dans aucune version Operations publiée. L'installation réelle est inchangée.

- **Retour possible à tout moment avant C4**, y compris si l'arrêt de la source est interrompu en plein milieu (trou découvert en écrivant la correction).
- **Second défaut trouvé et corrigé :** après un retour réussi, le contrôle V109 refusait la source ; aucune nouvelle bascule n'aurait pu démarrer.
- **Six arrêts, six retours** sur la même installation jetable, en 34 à 61 s : Ctrl-C pendant l'arrêt, processus tué pendant la sauvegarde, processus tué pendant la reconstruction, validation refusée, refus humain après validation, changement d'avis après autorisation.
- **Après abandon**, `authorize-cutover` et `release-target` refusent définitivement.
- **Bascule complète ensuite réussie** sur cette même source. Le retour et le redémarrage de l'ancienne installation sont alors refusés.

À retenir pour C4 : attendre environ une minute après la connexion de validation, sinon le port 18084 peut encore être réservé (refus sans effet, à relancer).

Limite restante : installer une autre version Operations après un échec change l'empreinte de configuration de la source et empêche toujours le retour. Il faut donc revenir à la source **avant** d'installer un correctif.

Reste à faire, chaque étape séparément approuvée : publication puis installation d'ops-34.

### Assistant étendu à la bascule, répété en local (2026-12-23)

Fusionné dans `main` ([PR 442](https://github.com/Hopeful117/devlog-ai/pull/442), `567fd5d1`, CI verte). L'installation réelle est inchangée.

| Mode | Étape | Ce que vous faites |
|---|---|---|
| `prepare` | C2 | Nom, mot de passe masqué, puis `oui` pour arrêter DevLog. En cas d'échec, le retour est proposé aussitôt |
| `activate` | C3 et C4 | `oui` pour autoriser, puis `oui` pour ouvrir (définitif), puis le mot de passe pour comparer vos accès |
| `return` | Retour | `oui` pour revenir à l'installation d'origine |

Commandes prévues, **seulement après l'installation d'ops-34** et avec votre accord à chaque étape :

```bash
python3 -B tools/standalone/owner_assistant.py prepare --root ~/devlog-standalone/target-rc19-0297 --recovery-identity CLE --backups ~/devlog-standalone/backups --destination ~/devlog-standalone/permanent
```

```bash
python3 -B tools/standalone/owner_assistant.py activate --root ~/devlog-standalone/target-rc19-0297 --backups ~/devlog-standalone/backups
```

```bash
python3 -B tools/standalone/owner_assistant.py return --root ~/devlog-standalone/target-rc19-0297 --backups ~/devlog-standalone/backups
```

Répété sur l'installation jetable (réponses saisies par un script, signature d'ops-34 simulée) : refus avant tout arrêt, échec en pleine reconstruction puis retour,
refus de chaque étape, retour après autorisation, assistant tué pendant la sauvegarde puis retour, bascule complète avec les mêmes accès avant et après.
Un contrôle a d'abord échoué (relancer `activate` après l'ouverture) ; corrigé et rejoué. Les noms de sauvegarde sont choisis par l'assistant, à la place de celui proposé en C1.

## 3 octodecies. ops-34 préparée en local (2026-12-23)

ops-33 déclarée comme prédécesseur : fusionné ([PR 443](https://github.com/Hopeful117/devlog-ai/pull/443), `68d318ea`, CI verte).

- **Construction :** deux archives identiques, porte de prépublication réussie, ops-33 y installe ops-34. Témoin : la même recette reproduit l'ops-33 publiée
  à l'octet près, et sa vraie signature est valide.
- **Contenu :** seuls `deploy.py`, `fresh_cutover.py`, `maintenance.py` et le manifeste changent. Ces fichiers sont identiques à ceux de la version répétée.
- **Reconstruite depuis `68d318ea`, mêmes contrôles réussis.** Empreintes attendues à la publication depuis ce commit : archive
  `6485a14b167d2bb2d2f466ec10e390909b29536d014ab17333dbf03b2dff6605`, manifeste `f0f72963e5b9f3ee5fcdac4fe40c8cd4a65ceedc583d6313171da321dc0b5a8c`.
- **À surveiller :** `test_ghcr_package_setup` (sans rapport) a échoué une fois sous charge, cause inconnue ; 30 relances réussies.
- **Suite, chaque étape séparément approuvée :** publication d'ops-34, installation réelle, puis C2.

## 3 novodecies. ops-34 publiée (2026-12-23)

ops-34 est **publiée en mode Development** dès la première tentative (exécution 51441190502, source `68d318ea`), sans tag ni release permanente.

| Identité | Valeur |
|---|---|
| Manifeste | `f0f72963e5b9f3ee5fcdac4fe40c8cd4a65ceedc583d6313171da321dc0b5a8c` |
| Archive | `6485a14b167d2bb2d2f466ec10e390909b29536d014ab17333dbf03b2dff6605` |
| Attestation | `22bfe744c6d016d7e1dcd9819df65baa480beb2d351368b8d0273035981a73df` |

- Identique à l'octet près à la construction locale. Sa vraie signature est valide.
- Ajoutée à l'archive locale. L'artefact CI expire le 6 janvier 2027 à 21 h 23 UTC.

**Installée sur l'installation réelle** le 2026-12-23 à 22 h 25, par ops-33 (code 0). Conteneurs, volumes et V109 identiques ; seuls le sélecteur et le verrou
ont changé, plus 28 fichiers d'ops-34, identiques à l'archive. Chaîne complète acceptée avec les vraies signatures (13 maillons). Aucune bascule en cours ne bloque.
Journal : `~/devlog-standalone/logs/hdil13-ops34-20261223.log`. C2 est techniquement possible, avec votre accord.

### Premier essai réel de C2 (2026-12-23) : arrêté avant tout arrêt de DevLog

Opération `7e478b8c-5d48-4819-9cce-5af5e93069d4`, contrôles réussis, `oui` de l'utilisateur, puis refus à `MAINTENANCE_LOCKED` : `DeploymentBlocked (raw details withheld)`.
Aucun service arrêté, aucune sauvegarde ni destination créée, journal précédent intact ; seul le fichier de verrou a changé.

- **Où :** la seconde vérification de la source V109, faite sous verrou juste avant l'arrêt. L'outil masque la cause exacte ; elle n'est donc pas prouvée.
- **Cause la plus probable : un échec passager d'une vérification de signature en ligne.** Chaque passage lance 44 `gh attestation verify` ; un seul échec suffit à refuser, sans nouvel essai.
  Le même contrôle avait réussi 2 minutes plus tôt, puis 3 fois sur 3 ensuite (sans verrou). Sous verrou, il avait réussi lors de B5 et B6 avec ops-33.
- **Trou de la répétition :** sur l'installation jetable, les réponses de `gh` étaient mises en cache. Un échec en ligne n'y était pas possible.
- **Conséquence :** après l'arrêt, la préparation ne refait pas ces vérifications en ligne, mais `return` les refait. Sans Internet ou GitHub, le retour serait refusé jusqu'au rétablissement ;
  il peut être relancé.
- **Amélioration possible (ops-35) :** réessayer une vérification en ligne échouée, sans jamais l'ignorer, et afficher la cause.

### C2 réussi au second essai (2026-12-23)

Opération `52e916f9-feb6-4d39-85a9-7d19f55106e7`, 1 044 s au total, DevLog arrêté vers 22 h 43. État : `READY_FOR_SEPARATE_CUTOVER`.
Sauvegarde vérifiée (1,70 Go), 11 projets, 2 454 commits, nombres de lignes et catalogue identiques à la source, identité d'installation exacte, connexion et accès vérifiés.
Destination `~/devlog-standalone/permanent`, projet Docker `dlrestore-ccb816f60a504aa5`, refermée. Source arrêtée, volumes et conteneurs inchangés.
**Les deux installations sont arrêtées.** Suite : revue C3, puis `activate` (C4, définitif) ou `return`.

### C3 et C4 réussis : bascule terminée (2026-12-23, 22 h 58)

L'utilisateur a relu le résultat de C2, autorisé puis ouvert la nouvelle installation avec l'assistant. Opération `SUCCEEDED`, étape `CUTOVER_COMPLETE`, 49 s.
Installation permanente : `~/devlog-standalone/permanent`, cinq services sains, redémarrage automatique rétabli, reçu définitif enregistré. DevLog a été arrêté environ 15 min.
L'ancienne installation reste arrêtée ; ses volumes, ses conteneurs et la sauvegarde sont conservés. **Le retour n'est plus possible.**
Comparaison finale des accès par l'assistant : accès identiques à ceux d'avant (`devlog-ai` 200, les dix autres projets 404).

### D1 : installation permanente désignée (2026-12-23, 23 h 00)

Avec l'accord de l'utilisateur, `.development-policy.json` (mode 600, portée `PERMANENT_PERSONAL`) a été créé une seule fois dans `~/devlog-standalone/permanent`, selon la procédure documentée. C'est le seul fichier écrit ; aucun service n'a été redémarré.
Avant : installation disponible, reçu de bascule et volumes valides, aucune désignation. Après : désignation acceptée par ops-34, continuité Operations, signatures de la version et services en marche conformes.
Contrôle des accès refait par l'utilisateur après la désignation : `devlog-ai` 200, les dix autres projets 404, comme avant. **D1 terminée.**

### D2 : installation permanente sauvegardée (2026-12-23, 23 h 14)

`backup.sh` d'ops-34, avec l'accord de l'utilisateur : 7 min 17 s au total, contrôles et redémarrage compris. Résultat `VERIFIED`, fichier
`devlog-cda8c6278d8748ec-permanent-20261223-230736.age` (2,31 Go), backupSet `c194b639-5a12-4453-b640-76308069264c`, 738 éléments,
empreinte `619d0c61c06b45334e404ae9be2c0230009a98b19d48b07a0508872ceb85297c`. Relecture complète refaite séparément : `VERIFIED`. Restauration non essayée.
Cinq services sains, mêmes conteneurs, images et volumes ; seul le verrou de maintenance a changé parmi les fichiers comparés (hors `secrets`).
Copiée sur le disque externe `sda1`, dossier `devlog-backups`, puis relue directement depuis ce disque : même empreinte. Clé privée non copiée. **D2 terminée.**

### D3 : étape `desktop` de l'assistant écrite et répétée en local (2026-12-23)

`owner_assistant.py desktop --root INSTALLATION --secret-file FICHIER` crée l'identité `devlog-mcp-claude-desktop`, garde son secret dans un nouveau fichier privé et contrôle ses accès. Branche locale `hdil13-desktop-client`, non commitée. 1 379 tests réussis ; répétition jetable réussie, refus et interruptions compris.

**Ordre modifié : D4 avant D3.** Avec V109, Core refuse à cette identité même ses projets autorisés (D-8, déjà connu). La lecture ne peut être prouvée qu'après l'installation du candidat `e9641409…`.

**D4 répétée au passage** sur l'installation jetable, après bascule et désignation : contrôle préalable, puis mise à jour officielle en 106 s, services sains. Signature de la version Operations simulée.
Écart avec le réel : le `.env` réel nomme encore les images de rc.23. D'après le code, seul leur format est contrôlé quand une version active est enregistrée ; `development-preflight` le confirmera, en lecture seule, avant tout arrêt.

**Étape `desktop` fusionnée dans `main`** ([PR 444](https://github.com/Hopeful117/devlog-ai/pull/444), `efa02c2c`, CI verte).

### D4 : contrôle préalable réussi sur l'installation réelle (2026-12-24)

`development-preflight` d'ops-34, en lecture seule, 80 s : `COMPATIBLE`, V109 (`b0a580e6…`) vers `1054fa60…`, portée `PERMANENT_PERSONAL`, sauvegarde préalable `VERIFIED`. Les anciens noms d'images du `.env` ne bloquent pas.
Installation identique avant et après (conteneurs, volumes, 729 fichiers, hors `secrets`). La mise à jour elle-même reste à autoriser.

### D4 réussie : mise à jour installée (2026-12-24, 00 h 16)

`development-update` d'ops-34, avec l'accord de l'utilisateur : 12 min 25 s au total. Opération `SUCCEEDED`, étape `VERIFIED`, migration `SUCCEEDED` (schéma 109 vers 111). Version active `1054fa60…`, candidat `e9641409…`.
Sauvegarde préalable vérifiée par l'outil : `devlog-cda8c6278d8748ec-before-update-20261224-000354.age` (2,31 Go), backupSet `95f02318-2787-4c21-a56f-3c6638e472f1`. Restauration non essayée, pas de copie externe.
Données : mêmes nombres de lignes dans les 69 tables d'origine, sauf l'historique des migrations (+2) et les travaux de synchronisation (+2) ; quatre tables nouvelles et vides. Appartenances aux projets identiques. Cinq services sains, mêmes volumes. Relecture séparée : continuité Operations, vraies signatures et services conformes.
**D4 terminée.** Prochaine étape : D3, avec l'étape `desktop` de l'assistant.

### D3, premier essai : refusé sans modification (2026-12-24)

L'assistant s'est arrêté : l'identité `devlog-mcp-claude-desktop` **existe déjà** dans Keycloak, contrairement au relevé documenté. Aucun fichier secret créé, ancien fichier intact, cinq services sains.
Ses réglages et la validité de l'ancien secret (fichier du 15 novembre) sont inconnus. L'assistant ne contrôle les réglages qu'avec un fichier secret écrit par lui. Pas de relance avant revue avec l'utilisateur.

**Contrôle en lecture seule ajouté : `desktop --check`.** Branche locale `hdil13-desktop-check`, non commitée. Il nomme les écarts de réglages et de rôles, essaie le secret existant et contrôle les accès. 1 382 tests réussis ; répété sur l'installation jetable avec une identité préexistante conforme, puis non conforme. À lancer par l'utilisateur sur l'installation réelle.

**Résultat sur l'installation réelle (2026-12-24) :** réglages et rôles de l'identité conformes ; ancien secret du 15 novembre refusé par Keycloak (401). Accès non testés, faute de jeton. Rien n'a changé. Il faut remplacer le secret, avec l'accord de l'utilisateur.

**Remplacement ajouté : `desktop --replace-secret`.** Même branche locale, non commitée. Il garde l'identité conforme et ne change que son secret, écrit d'abord dans un nouveau fichier. Répété sur l'installation jetable, interruptions comprises. À lancer par l'utilisateur.

### D3 réussie : identité de Claude Desktop prête (2026-12-24, 00 h 58)

Secret remplacé par l'utilisateur avec `desktop --replace-secret` ; autres réglages inchangés. Accès constatés : `devlog-ai`, `trading-os` et `claude-context-optimizer` 200, les huit autres 404.
Nouveau secret dans `~/.config/claude-desktop/devlog-mcp-client-secret-permanent` (mode 600) ; ancien fichier et configuration de Claude Desktop intacts. Installation identique avant et après (hors `secrets`). **D3 terminée.** Prochaine étape : D5.

Contrôle et remplacement du secret fusionnés dans `main` ([PR 445](https://github.com/Hopeful117/devlog-ai/pull/445), `10c6d961`, CI verte).

### D5, préparation : démarrage du lanceur trop long (D-15, 2026-12-24)

Mesuré en lecture seule sur l'installation réelle : 85 à 86 s de contrôles avant le démarrage du serveur MCP. 34 appels `gh attestation verify` l'un après l'autre, dont 24 distincts, pour 80 s au total. La durée augmente à chaque version Operations.
Le délai de Claude Desktop n'est pas établi. Ses journaux montrent des requêtes abandonnées (« Request timed out ») ; la valeur usuelle du protocole est 60 s. La répétition A4 mesurait 20 à 25 s, avec des réponses de signature en cache.
Configuration de Claude Desktop non modifiée. Correction à décider avant D5.

**Corrigé et répété (2026-12-24), fusionné (PR 446, `2734a6b7`).** Le lanceur fait les 24 vérifications distinctes en parallèle, six au plus à la fois, puis exécute les contrôles d'origine, qui décident seuls. Aucun échec n'est mémorisé et rien n'est gardé d'un démarrage à l'autre.
- Installation réelle, lecture seule, sans démarrer le serveur : 15,5 s, 15,9 s et 17,8 s de contrôles.
- Installation jetable, lanceur complet : serveur prêt en 19 s environ (signatures en cache), lecture autorisée, projet refusé, signatures invalides refusées, deux lancements simultanés acceptés.
- À prévoir en D5 : `gh`, `java` et `docker` doivent être trouvés dans le `PATH` fourni par Claude Desktop, sinon le lanceur refuse de démarrer. Le démarrage complet sur l'installation réelle reste à mesurer.

### D5 exécutée (2026-12-24, 02:01)

- Lanceur installé dans `~/.local/share/devlog-desktop-launcher` (dossier 700, fichiers 400) : `standalone.py` du commit `2734a6b7` (`de329e81…`), `operations.py` (`03cae704…`) tiré de l'archive ops-34 revérifiée.
- Essai avant branchement, avec l'entrée exacte et l'environnement de Claude Desktop, deux fois : serveur prêt en 21,5 s et 21,1 s ; 38 outils ; trois projets autorisés lisibles ; deux projets refusés et un projet inexistant : même réponse « not found ». Aucun secret ni jeton dans la sortie.
- Configuration de Claude Desktop : seule l'entrée `devlog` remplacée, reste identique, contrôlé deux fois. Sauvegarde : `~/.config/claude-desktop/claude_desktop_config.before-permanent-20261224-020100.json` (`177be53a…`).
- Installation réelle inchangée. Pas encore pris en compte par Claude Desktop, qui n'a pas été redémarré. L'empreinte Operations figure dans l'entrée : à mettre à jour à chaque version.

### D6, relevé en lecture seule (2026-12-24) : propriétaire des volumes perdu (D-16)

- **Lecture stricte, par le lanceur installé :** `devlog-ai` à la révision exacte `e51a90cb…` (11 décembre) acceptée, 20 éléments ; révision `2734a6b7…` refusée (`SOURCE_REVISION_UNAVAILABLE`) ; projet refusé : `STRICT_ROUTE_OR_PROJECT_UNAVAILABLE`. Aucune exception de confiance configurée.
- **Espace documentaire :** 12 copies, toutes en `HEAD` détaché et sans modification, plus deux restes de laboratoire (`lab-work`, `sync-lab.git`). Les 26 636 entrées appartiennent à 0:0 ; Core tourne en 999 et ne peut pas y écrire. Git y signale « dubious ownership ». Import d'historique et actualisation ne peuvent donc pas aboutir (déduit du code et des droits, non essayé).
- **Volume du moteur IA (`/data`) :** même défaut. Les trois bases SQLite (liaisons, identifiants, OAuth) sont en lecture seule pour le moteur. Toute écriture échouera (déduit des droits, non essayé) ; aucune erreur de ce type dans ses journaux à ce jour.
- **Cause :** la sauvegarde enregistre tout en 0:0 (`recovery.py`, `volume_command`) et la restauration ne rend pas les volumes à leur compte. PostgreSQL n'est pas touché (999) ; le volume Keycloak est en 0:0 mais accessible en écriture.
- **Pourquoi la répétition ne l'a pas vu :** le même défaut existe sur l'installation jetable pour `/data`, mais aucun contrôle n'y écrivait, et son espace documentaire était vide.
- Aucune donnée perdue. Installation réelle inchangée par le relevé.

### D-16 corrigé et répété en local (2026-12-24)

- **Code** (branche `hdil13-restore-ownership`, non commité) : la restauration rend `ai-data` et `core-workspaces` au compte déclaré par l'image de chaque service, avant tout démarrage, et refuse sinon. Livraison par la prochaine version Operations.
- **Réparation répétée sur l'installation jetable**, depuis l'état constaté sur la vraie : 34 s, sans redémarrage, contenu identique, mêmes conteneurs. Avant : import d'historique et écriture IA refusés. Après : les deux fonctionnent, révision actuelle lue strictement, autre révision refusée.
- **Vraie sauvegarde puis restauration isolée avec le code corrigé :** réussies (73 s) ; les deux volumes sont accessibles en écriture.
- D-11 confirmé : `sync_project_history` répond « unavailable » au bout de 60 s alors que l'import aboutit. Vérifier par la lecture stricte.
- Non rejoué : une bascule complète avec cette correction. Installation réelle non réparée.

### D6 exécutée (2026-12-24, 02:47 à 02:50)

- Code fusionné (PR 447, `77571194`). Volumes réels réparés avec lui en 116 s : 26 640 entrées passées de 0:0 à 999:999, contenu identique, aucun redémarrage, aucun fichier d'installation changé hors verrou.
- Bases du moteur IA : écriture acceptée (essai annulé, aucune trace), intégrité correcte.
- Import de `devlog-ai` depuis GitHub par `sync_project_history` : réussi en 116 s côté Core (HTTP 200) ; l'outil avait répondu « unavailable » à 60 s (D-11). Pas relancé.
- Lecture stricte par le lanceur installé : révision exacte `77571194…` acceptée (20 éléments), ancienne révision `e51a90cb…` et projet refusé rejetés.
- Reste l'avertissement `PROJECT_CONTEXT_STALE` : l'analyse de référence du projet est antérieure. Les autres projets n'ont pas été actualisés.

### D7, premier essai (2026-12-24, 02:54) : non probant

- L'utilisateur signale `devlog` actif et une recherche réussie. Les traces ne le confirment pas pour la nouvelle installation : application Claude Desktop en marche sans interruption depuis le 22 décembre à 14:28, aucun démarrage du nouveau lanceur, aucune requête reçue par Core depuis le dernier essai de l'agent (02:50:48).
- Configuration toujours correcte. À refaire après un arrêt complet de l'application.

### D7, second essai (2026-12-24, 02:55) : Desktop connecté, document demandé non livré (D-17)

- Vrai Claude Desktop, redémarré à 02:55:54 ; quatre démarrages du lanceur installé, tous prêts en moins d'une minute après l'ouverture, sans dépassement de délai. Requêtes reçues par la nouvelle installation, aux heures de l'essai.
- `devlog-ai` : 2 commits trouvés. `portfolio` : « not found » (404), conforme : ce projet n'est pas autorisé pour cette identité.
- Lecture stricte à `77571194…` : mode et révision confirmés, mais ADR-093 absent de la réponse. Les contrôles précédents de l'agent comptaient les éléments sans vérifier la présence du document : ils ne prouvaient que la révision.
- **D-17, cause :** sans question, le document demandé n'est pas retenu avec un passage de texte, ou la réponse atteint sa taille limite ; il est alors écarté sans être nommé (`INSUFFICIENT_PROOF_CONTENT`, `PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT`). Avec une question nommant ADR-093, le lanceur le renvoie : 2 475 caractères, 27 phrases sur 27 identiques à Git à cette révision. Selon la formulation, il peut encore manquer.
- L'avertissement `STALE` ne l'explique pas : le document vient bien de la révision demandée.
- Secondaire : la ressource `devlog://projects` est annoncée mais illisible.
- Configuration : entrée `devlog` intacte ; Claude Desktop a modifié trois de ses propres préférences.
- Reste : obtenir ADR-093 depuis Claude Desktop avec les paramètres exacts.

### D7 réussie (2026-12-24, 03:00)

- ADR-093 lu par Claude Desktop (onglet Code) en mode strict à `77571194…` : première phrase exacte, contenu complet, 20 éléments sur 27 livrés.
- Origine prouvée : appel de 02:00:14 UTC traité par l'instance `46a70b51`, dont le lanceur installé a pour parent direct l'application Claude Desktop ; requête 200 reçue par Core à 02:00:15. C'est la même instance qui a servi la recherche autorisée et le refus de `portfolio`.
- Réserve : la mise à jour D4 a précédé le branchement de Desktop (décision 2). La conservation de Desktop à travers une mise à jour n'a donc pas été observée sur l'installation réelle, seulement en répétition.

### AC36 acceptée par l'utilisateur (2026-12-24)

Avec la réserve sur la mise à jour antérieure au branchement de Desktop. Inscrite dans la Story, branche locale `hdil13-ac36-acceptance`, non commitée.
Reste avant la clôture de HD-IL-13, chaque étape avec son approbation : ops-35 avec la restauration corrigée (publication, installation, nouvelle empreinte dans l'entrée Desktop), puis baseline (D8). Répéter une bascule complète avec cette restauration avant de publier.

### ops-35 préparée et bascule complète répétée en local (2026-12-24)

Acceptation d'AC36 fusionnée (PR 448, `5965471f`). ops-35 : branche locale `hdil13-ops35-predecessor`, non commitée, rien de publié ni d'installé en réel.

- **Construction** depuis `5965471f` : deux archives identiques (`035166ea…`, manifeste `32bd8bb1…`), porte réussie, ops-34 publiée reproduite à l'octet près. Seuls `recovery.py` et le manifeste changent. 1 398 tests d'outillage réussis.
- **Bascule complète réussie** (préparation 192 s, ouverture 106 s) avec un vrai dépôt dans l'espace documentaire : propriétaires et contenu identiques à la source, écriture par Core et le moteur IA **sans réparation**.
- **Ensuite :** mise à jour vers `e9641409…` (136 s), lanceur complet, import d'historique, ADR-093 lu à la révision actuelle, sauvegarde puis restauration isolée avec ops-35 installée. D-11 toujours présent (« unavailable » à 60 s, import abouti).
- **Erreurs de mon banc d'essai, corrigées :** archive ops-34 non visible du conteneur, noms d'images et images cibles non préparés, nom du projet restauré mal lu. Un écart d'un fichier au second contrôle venait de mes essais d'écriture : rejoué, même empreinte.
- **Non répété :** passage d'ops-34 à ops-35 sur une installation permanente déjà mise à jour, puis lanceur avec la nouvelle empreinte. La signature d'ops-35 était simulée et les réponses de `gh` en cache.
- **Pas inclus :** nouvel essai et cause affichée quand une signature en ligne échoue.

### Passage d'ops-34 à ops-35 répété en local (2026-12-24)

ops-34 déclarée comme prédécesseur : fusionné (PR 449, `5581484e`, CI verte). Remplace le point « Non répété » ci-dessus. ops-35 n'est ni publiée ni installée en réel.

- **Reconstruite depuis `5581484e`**, mêmes contrôles réussis. Empreintes attendues à la publication depuis ce commit : archive
  `ee75c22a65d28de7bdebc5830934a62c8ff5326a71374162bde2218e7b00a60a`, manifeste `9101335d26e25c3b927f9772aa7a8b7f6a9081974d28a8ccca2b63e0c27e74bb`.
- **Même parcours que l'installation réelle :** ops-34 publiée, bascule, mise à jour vers `e9641409…`, volumes laissés à 0:0 puis réparés, lanceur connecté.
- **Installation d'ops-35 par ops-34 :** 3 s, mêmes conteneurs sans redémarrage, volumes, schéma et accès identiques ; seuls le sélecteur et le verrou changent, plus 28 fichiers.
- **Lanceur inchangé :** il refuse l'ancienne empreinte et démarre avec la nouvelle. Entre l'installation et la modification de l'entrée `devlog`, un nouveau démarrage depuis Desktop est donc refusé.
- Import, lecture stricte et écritures réussis ensuite. Signature d'ops-35 toujours simulée.
- **Suite, chaque étape séparément approuvée :** publication d'ops-35, puis installation réelle avec la nouvelle empreinte dans Desktop.

### ops-35 publiée (2026-12-24)

**Publiée en mode Development** dès la première tentative (exécution 51498160383, source `5581484e`), sans tag ni release permanente.

| Identité | Valeur |
|---|---|
| Manifeste | `9101335d26e25c3b927f9772aa7a8b7f6a9081974d28a8ccca2b63e0c27e74bb` |
| Archive | `ee75c22a65d28de7bdebc5830934a62c8ff5326a71374162bde2218e7b00a60a` |
| Attestation | `ae1da4382cb472ae982730999364b2a642fbc0874de032829d7fd719f51ea20c` |

- Identique à l'octet près à la construction locale et à la version répétée. Sa vraie signature est valide.
- Ajoutée à l'archive locale. Les artefacts CI expirent le 7 janvier 2027 à 3 h 12 UTC.
- **Pas encore installée.** L'installation réelle et l'entrée Desktop utilisent toujours ops-34.

### ops-35 installée sur l'installation réelle (2026-12-24, 04:15)

- Installée par ops-34 en 20 s, code 0, première tentative, vraie signature. Journal : `~/devlog-standalone/logs/hdil13-ops35-20261224.log`.
- Conteneurs (sans redémarrage), volumes et version active identiques ; seuls le sélecteur et le verrou ont changé, plus 28 fichiers. Fichiers d'ops-35 identiques à l'archive.
- **Claude Desktop :** seule l'empreinte de l'entrée `devlog` a changé, le reste du fichier est identique à l'octet près. Sauvegarde : `~/.config/claude-desktop/claude_desktop_config.before-ops35-20261224-041622.json`. Lanceur inchangé.
- Entrée testée par l'agent avec les réglages de Desktop : prête en 21,4 s, 38 outils, trois projets autorisés lisibles, `portfolio` et `dev-organizer` refusés.
- D-16 levé : une restauration future rend les volumes à leurs services.
- **Reste :** redémarrage complet de Claude Desktop par l'utilisateur, puis preuve dans les journaux que l'application démarre le lanceur avec ops-35. La réserve d'AC36 n'est pas levée d'ici là, et sa levée revient à l'utilisateur.

### Claude Desktop connecté avec ops-35 (2026-12-24, 04:30)

- Claude Desktop redémarré à 04:29:30. Ses deux lanceurs (04:29:33 et 04:29:54) descendent directement de l'application et portent l'empreinte `9101335d…`.
- Recherche faite par l'utilisateur : 542 résultats dans `devlog-ai`, `portfolio` « not found ». Le refus figure dans le journal de Desktop, par le lanceur de 04:29:54 (instance `70587b05`), à 04:30:27. Core a reçu les deux requêtes à la même seconde (200 et 404).
- **Portée pour la réserve d'AC36 :** la connexion Desktop survit donc à un changement réel de version Operations, avec la nouvelle empreinte. Une mise à jour de l'application DevLog elle-même après le branchement de Desktop n'a toujours été vue qu'en répétition. Décision à l'utilisateur.

### Installation d'ops-35 enregistrée ; déroulé proposé pour D8 (2026-12-24)

PR 450 fusionnée (`a2bfdc01`), CI verte. Réserve d'AC36 levée en partie sur décision de l'utilisateur ; la mise à jour de l'application après le branchement de Desktop reste une limite connue.

**D8, baseline : lu dans ops-35 et ADR-093 (D6 à D13), rien lancé.**

- **Effet :** un reçu immuable dans Core (installation, version, configuration, schéma, sauvegarde), et votre désignation de cette installation comme personnelle. Un seul par installation, sans remplacement ni annulation. Aucun droit accordé.
- **Déroulé de l'outil :** contrôles et première connexion ; confirmation de la sauvegarde ; arrêt, sauvegarde, redémarrage (D2 avait pris 7 min 17 s au total) ; plan définitif et seconde confirmation ; deux autres connexions ; enregistrement. Un refus avant l'enregistrement ne crée aucune baseline.
- **Conséquence :** ensuite, chaque installation d'une version Operations doit ajouter un reçu de succession dans Core, sinon elle est refusée.
- **Manque D-18 :** l'outil demande de coller trois jetons de connexion et deux phrases exactes. L'assistant terminal n'a pas de mode pour cela. À ajouter : mot de passe masqué et réponses `oui`, comme pour `grant`.
- **À répéter en local avant l'étape réelle, sur l'état actuel (ops-35, candidat `e9641409…`) :** refus à chaque question, interruption, enregistrement complet, relecture, seconde baseline refusée, puis installation d'une version Operations suivante avec succession, et lanceur Desktop.
- Cette succession n'a été prouvée qu'en CI, d'ops-30 vers ops-31, avec l'ancien candidat.

### Baseline dans l'assistant du terminal : répétée en jetable (2026-12-24)

- Branche locale `hdil13-baseline-assistant`, non validée dans Git. D-18 est corrigé, sous réserve de fusion.
- Deux saisies du mot de passe et deux questions ; pas de compte administrateur Keycloak.
- Répété sur une copie dans l'état de l'installation réelle : refus, mauvais mots de passe, coupure pendant la
  sauvegarde, coupure juste après l'autorisation, enregistrement complet, relecture, seconde baseline refusée.
- Version suivante (essai local ops-36, signature simulée) : installée par ops-35, un reçu de succession, lanceur OK.
- Défaut trouvé et corrigé : la commande exige aussi un terminal pour sa sortie d'erreur.
- Non répété : restauration d'une sauvegarde faite après la baseline, mise à jour applicative après la baseline.
- PR 451 fusionnée dans `main` (`9a551c6f`).

### Baseline enregistrée sur l'installation réelle (2026-12-24)

- Baseline `31cecd1e-0958-459c-9bd8-f0ddcb2f3f78`, opération `dce18089-e5ec-4c15-97c3-7863dfb5e8c4`,
  plan `a0bdb8ee…9217`, enregistrée à 04:40:36 UTC. Relue ensuite : `ESTABLISHED`, mêmes identifiants.
- Durée totale 678 s, arrêt des services 6 min 39 s. Sauvegarde vérifiée de 2,36 Go, suffixe `baseline-20261224-052918`.
- Conteneurs et volumes identiques ; seul le verrou a changé, plus cinq preuves ajoutées.
- Lanceur Desktop : 38 outils, trois projets autorisés lus, deux projets refusés.
- HD-IL-13 clôturé par décision humaine le 2026-12-24 ; PR 452 fusionnée dans `main`.

## 4. Autres écarts avec la répétition d'AC34

1. **La propriété vient avant la bascule.** `plan` et `apply` n'acceptent que la source jamais arrêtée. Sur la destination, seules l'inscription d'un opérateur et les révocations sont prévues.
2. **Le parcours AC35 n'a jamais été joué en entier.** La répétition créait l'accès directement en SQL.
3. **Le compte humain n'est pas prêt.** D'après les documents, son courriel n'est pas vérifié et il n'appartient à aucun projet. Le code refuse un compte non vérifié.
4. **Desktop n'a que des tests unitaires.** Le client Keycloak `devlog-mcp-claude-desktop` était absent. La configuration contient l'empreinte Operations : elle change à chaque version.
5. **L'espace de travail documentaire était inutilisable.** Il était périmé, avec un mauvais propriétaire de fichiers. Le code exige un `HEAD` détaché, exactement à la révision demandée. La manière prise en charge de le préparer reste à établir.
6. **L'espace disque était juste.** Il faut trois fois la taille des volumes plus 1 Gio pour la bascule, puis 5 Gio libres pour chaque mise à jour.

## 5. Étapes

### Phase A : sans toucher à l'installation réelle

| Étape | Contenu | Condition de sortie |
|---|---|---|
| A1 | Corriger D-1 à D-3 avec leurs tests | Suites complètes réussies, PR relue |
| A2 | Répéter localement la route avec un passage ops-15 → ops-16 **sans journal** | Continuité acceptée avant bascule, après bascule et après mise à jour |
| A3 | Répéter AC35 avec deux comptes synthétiques et de vrais jetons locaux | Accès et refus prouvés ; anciennes lignes identiques ; reprise après réponse perdue ; révocation |
| A4 | Répéter le lanceur Desktop avec un client MCP de test, et la lecture documentaire | Outils découverts ; lecture acceptée ; accès interdit refusé |
| A5 | Publier **une** version corrigée, nommée ici ops-32, avec ops-31 pour prédécesseur | Archive vérifiée et sauvegardée localement |
| A6 (faite, 3 nonies) | Une répétition complète en CI avec les artefacts publiés | Toutes les étapes réussies |

Si une répétition échoue : arrêt et revue avec vous, sans nouvelle version immédiate.

La correction est liée à l'installation réelle par des empreintes exactes. Les répétitions devront
donc remplacer ces constantes par des valeurs synthétiques. Elles prouveront la logique, pas les
valeurs réelles : celles-ci seront contrôlées en lecture seule à l'étape B1.

### Phase B : installation réelle, source encore active

Chaque étape demande un accord séparé.

| Étape | Contenu | Retour arrière |
|---|---|---|
| B1 (fait, 3 decies) | Relevé en lecture seule : versions, services, volumes, espace, réseau, état du rattachement | Sans objet |
| B2 (révisé, fait) | Pas de sauvegarde séparée possible : vérifier par déchiffrement celle du 19 décembre et la copier sur un autre disque. La nouvelle sauvegarde est faite par B5, avant toute modification des données | Sans objet |
| B3 (fait, 3 undecies) | Installer ops-30, ops-31, puis ops-32 | Aucun retour automatique ; une interruption se reprend avec la même archive |
| B4 (fait, 3 quaterdecies) | Rattacher ops-15 → ops-16, avec votre confirmation tapée | Ajoute une preuve ; ne change ni l'application ni les données |
| B5 (fait, 3 quindecies) | Avec l'assistant : courriel vérifié, puis inscription de l'opérateur (`enroll`, mode `LEGACY_EXCEPTIONAL`, deux connexions) | Révocation de l'opérateur |
| B6 (fait, 3 quindecies) | Ajouter le propriétaire (`plan`, puis `apply`) | Avant `apply` : révocation de l'autorisation. Après : le retrait du propriétaire n'est pas prévu par cet outil |
| B7 (fait, 3 quindecies) | Prouver l'accès à `devlog-ai`, le refus d'un autre projet et la conservation des anciennes lignes | Sans objet |

B5 et B6 arrêtent brièvement les services pour une sauvegarde à froid.

**Résultat : AC35 acceptée le 2026-12-23.**

### Phase C : bascule

| Étape | Contenu | Retour arrière |
|---|---|---|
| C1 (fait, 3 sexdecies) | Contrôle préalable : espace, ports, réseau, destination et chemin de sauvegarde neufs | Rien n'a changé |
| C2 | Capture finale, arrêt de la source, reconstruction, connexion de validation | **Non garanti avec ops-33** ; oui avec la correction D-14 (ops-34) |
| C3 | Revue avec vous, puis autorisation de bascule | **Non avec ops-33** ; oui avec la correction D-14 (ops-34) |
| C4 | Libération de la destination | **Point de non-retour** |

Après C4, la destination reçoit les nouvelles écritures. Revenir à la source perdrait ces
données : une panne se répare donc vers l'avant. La source, ses volumes et ses sauvegardes
sont conservés, et la source reste arrêtée.

### Phase D : usage permanent

| Étape | Contenu |
|---|---|
| D1 | Désigner la destination `PERMANENT_PERSONAL` et relancer les contrôles d'accès |
| D2 | Sauvegarder la destination |
| D3 | Préparer le client Keycloak dédié et son fichier secret privé ; vous effectuez les actions d'administration |
| D4 (**avant D3**) | Installer le candidat `e9641409…` par la mise à jour protégée ; vérifier données et propriétaires |
| D5 | Sauvegarder la configuration Desktop, y déclarer le lanceur, puis prouver lecture et refus |
| D6 | Préparer l'espace documentaire et prouver la lecture stricte à une révision exacte |
| D7 | Rouvrir Desktop et refaire les preuves D5 et D6 |
| D8 | Enregistrer la référence initiale (« baseline ») de ce candidat |

**Résultat : preuves d'AC36 prêtes pour votre acceptation**, si vous retenez ce candidat comme mise à
jour successeur (décision 2).

ops-32 sera déjà installée avant D8. La succession après baseline,
prouvée en CI avec ops-31, ne sera donc exercée réellement qu'avec une version Operations suivante.

## 6. Décisions qui vous reviennent

| # | Décision | Recommandation |
|---|---|---|
| 1 | Principe de correction des trois défauts | Approuvé le 2026-12-23 |
| 2 | Quelle mise à jour compte pour AC36 | Révisé après A4 : V109 → candidat `e9641409…` (publié), **avant** les preuves Desktop, car ni V109 ni V111 ne les permettent. La répétition a été rejouée avec ce candidat et réussit (3 nonies). |
| 3 | Qui est l'opérateur et qui devient propriétaire | Décidé le 2026-12-23 : l'utilisateur, pour les deux rôles. |
| 4 | Projet servant à prouver le refus | Fait : refus constaté sur les dix autres projets |
| 5 | Fenêtre d'arrêt pour B et C | À fixer après la répétition, avec les durées mesurées |
| 6 | Fusion de la branche AC34 dans `main` | Indépendante ; elle peut attendre |

## 7. Échéance

L'artefact CI d'ops-14 expire le **1er janvier 2027 à 20 h 10 UTC**, celui d'ops-15 le 2 janvier.
L'étape A6 les a téléchargés et réussit. Après cette date, la copie locale reste valable pour l'installation
réelle, mais la CI aura besoin d'une autre source. Ce n'est pas une raison pour sauter une étape.

## 8. Conditions d'arrêt

- État réel différent des documents, ou opération au résultat inconnu.
- Sauvegarde non vérifiée, espace insuffisant, ou service en mauvais état.
- Besoin de SQL direct, de modifier un journal ou de contourner un contrôle.
- Accès accordé au projet interdit, ou anciennes lignes modifiées.
- Deux écrivains possibles.

La seconde installation protégée, `devlog-0123456789abcdef`, reste hors du plan.

## 9. Sources et limites

- Sources : Story HD-IL-13, investigation « permanent installation », code de `main`, archives Operations locales.
- D-2 et D-3 ont été reproduits dans une copie jetable, avec les données de test du dépôt et des vérifications de signature simulées.
- D-1 est maintenant reproduit par un test qui échoue sur l'ancien code.
- DevLog n'a pas été consulté : son adresse configurée, `localhost:18080`, est servie par l'installation protégée, et un appel pourrait y écrire.
- Non établis : état actuel de l'installation, durées d'arrêt, compatibilité du vrai Desktop, préparation de l'espace documentaire.

## 10. Nettoyage après clôture (2026-12-24)

- Lot A supprimé avec l'accord de l'utilisateur : environnements de répétition, leur Docker, constructeur `hdil13-rehearsal`,
  dossiers temporaires et huit worktrees propres à cette session. Aucune branche supprimée.
- Lot B : 16 volumes supprimés avec accord (RC11, RC12, RC13, restauration `b4b3…`) et leur réseau vide. RC18 gardé, comme la
  documentation le demande.
- Lot C : neuf sauvegardes du 10 au 19 décembre (14,5 Go) déplacées avec accord sur le disque externe, dossier
  `devlog-backups`, empreintes vérifiées avant suppression et listées à côté. Celle de la baseline y est aussi copiée.
- Lot D supprimé avec accord : 40 worktrees propres, 36 enregistrements orphelins et 125 branches locales (123 contenues dans
  `main`, deux dans `hd-il-13-ac34-runners-d41-rewrite`). Branche `archive/q1-647f36fb` créée pour quatre commits absents de
  `main`. Les commits détachés `485c002f` et `a0d9e3e8` n'ont plus de référence ; `main` contient leurs changements équivalents.
- Contrôlé après le lot D : branches gardées, stashes et relevé de l'installation réelle identiques.
- Travail non committé archivé avec accord, dossiers d'origine inchangés : branches locales `archive/main-checkout-20261224`,
  `archive/cutover-wt-20261224`, `archive/cutover-incident-wt-20261224` et `archive/reconciliation-20261224`. Avec
  `reconcile/installation-lifecycle-baseline`, elles sont copiées sur le disque externe dans
  `devlog-ai-archives-git-20261224.bundle` ; restauration testée. Ne pas fusionner ni envoyer sur GitHub.
- Même archivage, avec accord, pour `archive/product-resumption-20261224` et `archive/integrated-rehearsal-20261224`, copiées dans
  `devlog-ai-archives-git-20261224-2.bundle` ; restauration testée. `story-0248` : tout est déjà dans l'historique Git.
- PR 421 fermée avec accord, branche gardée. PR 453 fusionnée : synthèse AC34 dans l'ADR-093 et la Story, retrait du workflow
  `ac34-rehearsal.yml`. Garder `hd-il-13-ac34-runners-d41-rewrite` (seul relevé complet) et `hd-il-13-ac34-rehearsal-evidence`.
- 116 branches GitHub fusionnées supprimées avec accord ; liste et commits dans [github-cleanup-2026-12-24.md](github-cleanup-2026-12-24.md). Six
  restent, dont `main`.
- PR 454 fusionnée : une publication permanente est refusée sans répétition de succession acceptée (registre vide).
- PR 455 fusionnée : la succession est testée avec la vraie application avant de signer une version Development. Première
  exécution sur GitHub : publication d'ops-36.
- À faire pour ops-36 : épingler ops-35 dans `authenticated-bootstrap-predecessors.json`. Avant toute publication permanente :
  créer `succession-rehearsal.yml`.
