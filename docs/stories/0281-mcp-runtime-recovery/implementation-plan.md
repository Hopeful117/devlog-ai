# Story 0281 - Implementation Plan

## Statut

**APPROVED AND IMPLEMENTED — owner accepted 2026-12-03; aggregate delivery merged 2026-12-04.**

Le Repository Analysis a été approuvé par le propriétaire le 2026-12-03. Le
propriétaire a demandé d'inclure les opérations concurrentes et a confirmé un
délai de drainage de 15 secondes, le backpressure borné et la révision ciblée du
comportement accepté en Story 0172. Le propriétaire a approuvé cette version du
plan et explicitement autorisé l'implémentation de Story 0281 le 2026-12-03.
Cette autorisation ne modifie pas les statuts de l'Epic ou de Story 0212 et
ne constituait alors aucune autorisation de commit, push, merge ou acceptance.

Le propriétaire a ensuite explicitement autorisé le 2026-12-04 l'assemblage
des changements résiduels compatibles, le commit de livraison, le push, le PR
et sa fusion. Cette autorisation distincte ne constitue pas l'acceptation
fonctionnelle de Story 0281.

Le lot a été livré par le commit `610e3cc6612885ee238b6b98d4130f23a6efb950`
dans le PR #286, fusionné le 2026-12-04 par
`e779d0233ed114f1bc7789ac22c66b27219109bf`. Le statut DevLog n'a pas été
revérifié après la fusion et aucune clôture `COMPLETED` n'est revendiquée.

## Objectif de l'implémentation proposée

Ajouter une récupération strictement bornée pour un échec d'authentification
transport ou une sortie inattendue du processus MCP enfant, tout en préservant
les opérations actives qui peuvent terminer de façon observable et en ne
rejouant que les requêtes explicitement sûres.

La récupération doit arrêter temporairement l'admission de nouvelles requêtes
par backpressure bornée sur le relais STDIN (sans queue applicative durable),
permettre un drainage limité des opérations déjà en cours, effectuer au plus un
renouvellement du bearer par cycle de récupération, puis rejouer séquentiellement
au plus une fois chaque opération dont l'erreur transport reconnue et
l'idempotence autorisent le rejeu. Toute ambiguïté, expiration du drainage,
arrêt, perte d'ownership ou échec de renouvellement conserve une issue
fail-closed.

## Contrat proposé

### Échec d'authentification concurrente — drainage proposé

1. Au premier échec reconnu par le classifieur de transport actuel
   (`is_transport_auth_failure`), réserver atomiquement un seul cycle de
   récupération et fermer l'admission. La validation des autres réponses doit
   continuer : le relais STDOUT ne doit pas bloquer pendant le drainage.
2. Le coordonnateur de récupération doit s'exécuter hors du lecteur STDOUT afin
   que les réponses des opérations en cours puissent être reçues. Le choix du
   seam de synchronisation est à vérifier; aucune deuxième autorité de retry
   n'est créée.
3. Le relais STDIN applique une backpressure bornée pendant le cycle. Il ne
   conserve pas de queue applicative et ne réordonne pas les trames; la requête
   en attente est transmise seulement si la session redevient prête avant la
   deadline globale. Sinon le runtime termine la session, sans prétendre que la
   requête a été traitée.
4. Conserver l'opération ayant reçu l'erreur comme candidate de retry uniquement
   si elle satisfait l'allowlist/contrat d'idempotence actuel et n'a pas déjà
   consommé son retry. Une opération non rejouable termine sans être rejouée.
5. Laisser les autres opérations déjà envoyées au child se terminer normalement
   et traiter leurs réponses de la génération courante. Une autre erreur
   transport reçue pendant le drainage rejoint le même cycle; elle ne démarre
   pas un renouvellement concurrent. Toutes les réponses ordinaires continuent
   d'être relayées exactement une fois.
6. Attendre la fin des opérations en cours jusqu'à un budget de drainage
   configurable et borné. À expiration, fermer le child, terminaliser chaque
   opération restante une seule fois et ne rejouer aucune opération dont le
   résultat n'est pas explicitement déterminé.
7. Quand il ne reste que des opérations ayant reçu une erreur transport
   explicite et autorisées au retry, effectuer au plus un renouvellement du
   bearer pour le cycle, remplacer le child une seule fois, rejouer le handshake
   et attendre le readiness avant tout replay.
8. Rejouer les opérations candidates séquentiellement, chacune au plus une fois,
   avec son `operationId` existant et sa réservation logique. Toute opération
   devenue ambiguë, non idempotente ou issue d'une génération obsolète n'est pas
   rejouée.
9. En cas d'échec du renouvellement, remplacement, handshake, arrêt concurrent
   ou dépassement du budget, appliquer une issue terminale unique et explicable.
   L'arrêt de l'instance garde priorité.
10. Rouvrir l'admission uniquement après readiness et après résolution du cycle.
    Aucun appel mis en attente n'est rejoué implicitement après une fin terminale.

### Sortie inattendue du child

- Utiliser le même gate d'admission et le même cycle de récupération lorsque le
  parent et STDIO restent vivants et que les opérations peuvent être résolues.
- Si aucune opération n'est active, le redémarrage peut suivre immédiatement le
  budget borné et le handshake.
- Si une opération n'a pas reçu de résultat, la classer non résolue; ne pas la
  rejouer simplement parce que le child est redémarré.
- Fermeture STDIN, disparition du parent, ownership inconnue et arrêt explicite
  restent terminaux et ne déclenchent jamais un redémarrage.

### Contrats et gouvernance

- Cette stratégie révise la limitation concurrente acceptée dans Story 0172;
  son approbation par le propriétaire est requise et doit être documentée comme
  succédant à cette limitation, sans réécrire l'historique.
- Le plan ne modifie pas les invariants de l'ADR-081. Tout changement qui
  nécessiterait de modifier l'ADR ou de déplacer l'autorité de retry vers Java
  déclenche un arrêt et une décision d'architecture séparée.
- Aucun budget numérique n'est inventé dans ce brouillon. Le propriétaire doit
  choisir la durée maximale de drainage; elle doit être finie, validée et
  couverte aux bornes par des tests. Le retry d'opération et le renouvellement
  restent au plus une fois chacun, selon les contrats existants.

## Décisions humaines confirmées

**D1 — Durée maximale de drainage : confirmée à 15 secondes** (2026-12-03).
Après cette limite, interrompre les opérations restantes une seule fois; ne
rejouer aucune opération dont le résultat est inconnu.

**D2 — Sémantique d'admission : backpressure bornée confirmée** (2026-12-03).
Les nouvelles trames STDIN attendent jusqu'au rétablissement du service ou la
deadline totale de récupération; aucune queue applicative durable, réponse
d'erreur synthétique ou exécution différée après une terminaison. Le plan devra
prouver la préservation de l'ordre et de l'intégrité stdio.

**D3 — Révision ciblée du comportement 0172 : confirmée** (2026-12-03). Pour le
scénario précis d'expiration transport avec opérations concurrentes, laisser
finir les appels déjà actifs dans la fenêtre bornée, effectuer un renouvellement
au plus, puis rejouer une fois uniquement les opérations ayant une erreur
transport reconnue et déjà éligibles au retry. Cette décision n'élargit ni
l'identité, ni l'autorisation, ni la délégation, ni l'allowlist de rejeu. Elle
doit être enregistrée comme évolution ultérieure; l'historique 0172 ne sera pas
réécrit.

**D4 — Issues terminales : règle de sûreté.** Si une opération n'a pas produit
un résultat déterminé avant la deadline, l'interrompre sans replay et reporter
son issue métier comme `UNKNOWN` lorsqu'elle ne peut être établie.
`UNKNOWN`/`NOT_EVALUATED` ne comptent jamais comme réussite.

## Phases de travail

### Phase 1 — Fermer les préconditions de gouvernance et le seam technique

- Préserver les décisions D1-D4 dans l'artefact de plan approuvé.
- Relire le statut de l'Epic et les artefacts 0212 au commit d'implémentation.
- Si l'Epic demeure « implementation not authorized », obtenir l'autorisation
  explicite requise pour le scope de cette Story; ne pas inférer cette
  autorisation de l'approbation du plan.
- Enregistrer dans Story 0172 un lien d'évolution vers 0281 après acceptation de
  la décision, sans altérer la description historique de son comportement
  accepté. Clarifier également les statuts contradictoires de 0212; ne pas les
  corriger par inférence.
- Vérifier le cycle de vie réel des threads de relais STDIN/STDOUT, des
  opérations réservées, du handshake et des réponses simultanées d'erreur
  d'authentification. Le code courant traite le retry dans `relay_stdout`;
  bloquer ce thread empêcherait le drainage. Le plan requiert donc un
  coordonnateur distinct ou un mécanisme équivalent, qui doit être démontré
  sans course ni double terminalisation. Si l'admission, le drainage ou le
  remplacement ne peut préserver les identités/réponses sans corrompre STDIO,
  suspendre et demander une décision; ne pas réduire les invariants pour faire
  passer les tests.

### Phase 2 — Ajouter la récupération contrôlée

- Modifier `tools/devlog_mcp/runtime.py` uniquement aux seams d'admission,
  suivi d'opération, récupération d'authentification et supervision.
- Sérialiser le cycle par une seule autorité; traiter plusieurs erreurs
  transport du même groupe sous un seul renouvellement, sans renouvellements ou
  enfants concurrents.
- Mettre à jour atomiquement les réservations et générations; conserver les
  `operationId`, IDs de requête et transitions terminales uniques.
- Ajouter un budget de drainage fini, une seule reacquisition transport par
  cycle et au plus un retry par opération éligible. Ne pas les fusionner en un
  budget implicite.
- Suspendre l'admission par backpressure bornée pendant le cycle, drainer les
  opérations existantes, puis rejouer uniquement les requêtes associées à des
  réponses reconnues par `is_transport_auth_failure` et éligibles au retry.
- Toute opération non résolue au timeout est interrompue sans replay; sa
  certitude métier est `UNKNOWN` si l'effet ne peut être établi.
- Ne pas modifier le mapping Java MCP, la délégation, les credentials, les
  clients hôtes ni les configurations machine locales.

### Phase 3 — Diagnostics

- Émettre des événements allowlistés et bornés pour tentative, succès et échec
  de récupération, avec `instanceId`, génération, code de cause, budget utilisé
  et résultat terminal lorsque disponibles.
- Ne pas inclure de bearer, message brut d'exception, payload JSON-RPC ou réponse
  MCP.
- Étendre `status.py` uniquement si les événements seuls ne rendent pas l'état
  terminal et l'action opérateur compréhensibles.
- Documenter dans `TOOLS.md` le périmètre exact et préciser que récupération
  enfant, renouvellement du bearer et reconnexion hôte sont des mécanismes
  distincts.

### Phase 4 — Tests provider-free

Ajouter des tests déterministes avec doubles contrôlés pour :

1. erreur transport avec plusieurs opérations : une seule récupération, aucune
   admission de nouvelle opération et aucun enfant concurrent;
2. opération active non fautive terminant pendant le drainage : réponse
   originale livrée exactement une fois;
3. plusieurs erreurs transport pendant le drainage : regroupées au même cycle
   et au plus un renouvellement;
4. appels sûrs avec erreurs transport explicites : retry séquentiel au plus une
   fois par opération, même identités logiques;
5. mutation non sûre ou résultat ambigu : aucun retry ni double effet;
6. délai de drainage à sa borne : timeout déterministe, opérations restantes
   terminalisées une fois, aucune opération inconnue rejouée;
7. renouvellement refusé, cooldown ou échec de handshake : aucune boucle de
   récupération, fermeture terminale et action diagnostique stable;
8. enfant mort au repos : remplacement borné et handshake, sans replay outil;
9. ancienne génération, arrêt concurrent, EOF ou parent disparu : aucun résultat
   obsolète livré, aucun enfant de remplacement;
10. ownership incertaine : aucune terminaison destructive et aucune reprise;
11. concurrence de plusieurs signaux superviseur/authentification : une seule
    réservation de cycle et un seul événement terminal par opération;
12. backpressure STDIN bornée pendant récupération, ordre des trames préservé et
    fin terminale sans exécution annoncée des trames non transmises;
13. événements/status sans secrets ni payloads et protocole STDOUT intact;
14. non-régression des tests Story 0172, renouvellement/retry 0212 et matrice
    0216.

Tout scénario `UNKNOWN` ou `NOT_EVALUATED` est rapporté comme non réussi, jamais
comme preuve de résilience.

## Fichiers prévus

- `tools/devlog_mcp/runtime.py` — logique de supervision/récupération, si le seam
  existant le permet sans changer les contrats établis.
- `tools/devlog_mcp/tests/test_runtime.py` — tests provider-free de récupération
  et de non-régression.
- `tools/devlog_mcp/status.py` — uniquement si nécessaire pour rendre le nouvel
  état consultable.
- `TOOLS.md` — documentation opérateur si le comportement visible change.
- Ce Story (`story.md`) et son Implementation Report — statut et résultats aux
  étapes correspondantes uniquement.

Les autres fichiers ne seront ajoutés qu'après justification au diff et accord
humain si cela élargit la surface.

## Ordre de validation

1. Tests ciblés nouvellement ajoutés pour récupération et concurrence.
2. `python3 -m unittest tools/devlog_mcp/tests/test_runtime.py -q`.
3. `python3 -m unittest discover -s tools/devlog_mcp/tests -q`.
4. Tests MCP Java ciblés uniquement si une modification Java est explicitement
   autorisée ultérieurement; aucun changement Java n'est prévu ici.
5. `git diff --check`.
6. Revue du diff complet et comparaison de chaque AC à une preuve.

Pas de credentials réels, Keycloak live, Core live, provider, client Claude ou
client OpenCode ne sont nécessaires ni autorisés par défaut pour ce plan.

## Risques et critères d'arrêt

- **Le protocole stdio ne peut pas être réattaché après EOF/sortie de thread.**
  Arrêt : pas de contournement par proxy ou changement de protocole sans nouvelle
  décision.
- **Une opération était exécutée avant la perte de réponse.** Arrêt de reprise
  et aucun rejeu, à moins d'une garantie serveur explicite.
- **Le backpressure ne peut pas être borné ou préserver l'ordre des trames.**
  Arrêt : aucune queue durable, trame perdue ou erreur protocolaire; demander une
  révision du contrat.
- **Ownership/génération indémontrable.** Fail-closed, pas de signalement ni
  suppression de processus non possédé.
- **Gouvernance 0212/Epic toujours contradictoire.** Pas de production code tant
  que le propriétaire n'a pas clarifié si l'autorisation nécessaire existe.
- **Le plan courant n'est pas approuvé ou l'autorisation d'implémentation
  manque.** Aucun changement de production; retourner au gate humain.

## Décisions préservées

- Java/Core reste autorité pour authentification, autorisation et délégation.
- Le runtime Python reste l'autorité unique des retries de ce chemin.
- ADR-081 et Stories 0172, 0212 et 0214 restent applicables.
- L'approbation du plan n'est pas une acceptance, ni un commit/push/merge.
- L'autorisation d'implémentation est un gate séparé et doit être explicite.

## Résultat attendu

Une récupération bornée qui suspend l'admission par backpressure, draine les
opérations observables au plus 15 secondes, renouvelle une seule fois et ne
rejoue que les opérations ayant une erreur transport reconnue et une garantie
d'idempotence existante. Les opérations ambiguës restent non rejouées;
l'expiration du drainage reste terminale et `UNKNOWN`. Le propriétaire a
approuvé le changement de périmètre par rapport à la limitation 0172, le plan et
l'implémentation. L'acceptance reste un gate humain séparé.

**Plan implémenté et accepté par le propriétaire; clôture de livraison en attente.**
