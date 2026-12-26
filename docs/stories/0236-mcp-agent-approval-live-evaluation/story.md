# Story 0236 — Permettre l'approbation de l'autorisation live par un principal agent MCP

## Status

**ACCEPTÉE TECHNIQUEMENT AVEC DES LIMITES — 2026-12-26, par le propriétaire du projet.**

Consignée selon la décision D6 de la
[revue de clôture de l'epic](../../investigations/revue-cloture-agent-response-reliability.md),
à partir des seules preuves existantes.

- **Preuves :** intégrée (`ee587481`, `0673d1d3`). Les tests couvrent l'approbation par un
  agent et l'approbation de sa propre demande.
- **Validation fonctionnelle :** aucune campagne n'a été lancée pour cette décision ; elle
  est différée à Product Value Validation.
- **Registre DevLog :** `REGISTERED`, inchangé par cette décision.

Statut précédent, conservé pour l'historique : `DESIGN_APPROVED`.

### Contrat en vigueur

Un agent autorisé peut approuver sa propre demande d'évaluation. **Cette approbation
technique n'est pas une approbation humaine.** Elle ne vaut ni pour une décision
fonctionnelle ou d'architecture, ni pour la validation d'une proposition. Lancer une
campagne exige toujours l'accord humain prévu par notre méthode de travail.

| Garantie demandée | État dans le code |
|---|---|
| Autorisation préalable | Établie. L'agent doit être celui de la configuration, sur un projet déclaré |
| Projet, plan, digest, expiration, budgets | Établie. Core revérifie le plan et l'expiration ; les plafonds viennent du contrat enregistré |
| Exécution autorisée séparément | Établie comme étape distincte, à usage unique. Le même agent peut faire les deux étapes |
| Identité et décisions traçables | Établie : demandeur, approbateur, consommateur et dates sont enregistrés |
| Aucune assimilation à un accord humain | **Non garantie par le code**, voir ci-dessous |
| Accord humain avant une campagne | **Non contrôlé par le code** ; il repose sur la méthode de travail |

### Limites acceptées

- L'enregistrement contient l'identifiant de l'approbateur, mais pas s'il s'agit d'un
  humain ou d'un agent.
- Deux outils MCP parlent encore d'approbation humaine :
  `request_bounded_live_evaluation_authorization` (« Request human approval ») et
  `approve_bounded_live_evaluation_authorization` (« as the human principal »).
- Le scope `MCP_LIVE_EVALUATION_AUTHORIZE` n'est contrôlé que pour une délégation, et
  aucune délégation ne peut aujourd'hui le porter. Pour l'agent configuré, c'est la
  configuration du projet qui autorise. Un membre humain du projet, même simple lecteur,
  peut aussi approuver.
- Aucun test ne couvre le refus prévu par le critère 3.

Ces limites sont à traiter avant toute reprise des campagnes.

### Formulations remplacées

La conception ci-dessous a changé en cours de route. Ne s'appliquent plus : la contrainte
« approbateur différent du demandeur », le schéma à deux agents, le scope
`MCP_LIVE_EVALUATION_APPROVE` et l'option `allowSelfApprovalForAuthorizedPrincipals`, qui
n'existent pas dans le code.

## Context

Le flux MCP-only pour l'évaluation live boundée est bloqué au step d'approbation :
`approve_bounded_live_evaluation_authorization` retourne `REJECTED / "human approval was not accepted"`
quand appelé par un principal MCP.

**Cause** : `LiveEvaluationAuthorizationService.approve()` vérifie que le principal est un
"principal humain". Or, en transport MCP (stdio ou HTTP avec token de service), tous les
principals sont des agents — il n'existe pas de "principal humain via MCP". L'intent de la
contrainte de gouvernance était d'empêcher l'auto-approbation (le même agent qui demande
ne peut pas approuver), pas d'exiger une session OAuth humaine hors-MCP.

**Conséquence** : Le flux entier doit être piloté via MCP (contrainte opérationnelle), mais
le step d'approbation force à sortir du flux MCP pour utiliser l'API REST ou l'interface
Angular — ce qui brise la contrainte.

**Gap de design identifié lors de** : Évaluation live Q1 2026-11-24.

## Governing ADRs

- ADR-006 — Trust et gouvernance AI : AI output = `ValidatableProposal`
- Story 0229 — MCP Live Evaluation Authorization (implémentation actuelle à corriger)

## Design

### Invariant de gouvernance à préserver

Le flux doit être **entièrement pilotable par un seul principal MCP**. Un principal agent ayant
le scope `MCP_LIVE_EVALUATION_AUTHORIZE` peut approuver sa propre demande.

Le gate de gouvernance effectif est le plan READY : `prepare_bounded_live_evaluation` vérifie
contractuellement tous les paramètres contre les constantes hardcodées du Core (digest oracle,
limites opérationnelles, identités runtime, contrat pricing). C'est ce step qui constitue
la barrière technique réelle, pas l'approbation.

**Correction de design (2026-11-24)** : La contrainte initiale `approverId != requesterId` a été
retirée car elle rendait le flux opérable uniquement avec deux principals distincts, ce qui brise
l'exigence d'un flux entièrement pilotable par MCP depuis une seule session.

### Modification `LiveEvaluationAuthorizationService.approve()`

**Supprimer** le check "principal humain requis" et la contrainte anti-self-approval.

**Conserver** :
- Le principal doit avoir le scope `MCP_LIVE_EVALUATION_AUTHORIZE`
- L'autorisation doit être dans l'état `PENDING` et non expirée
- Le `planDigest` doit correspondre au plan lié

```java
// AVANT (à supprimer)
if (!principal.isHuman()) {
    return rejected("human approval was not accepted");
}

// APRÈS : vérification de scope uniquement, tout principal MCP autorisé peut approuver
authorize(principal, preparation);  // scope MCP_LIVE_EVALUATION_AUTHORIZE
```

### Vérification du scope

Le scope `MCP_LIVE_EVALUATION_APPROVE` doit être déclaré dans `CoreProjectAuthorizationService`
et délégué au principal MCP via la configuration de délégation de projet. Ce scope est distinct
de `MCP_LIVE_EVALUATION_PREPARE` pour permettre deux principals différents dans le flux.

### Flux MCP-only résultant

```
Agent A                           Agent B (différent de A)
   │                                   │
   ├── prepare_bounded_live_evaluation  │
   │   → plan READY                    │
   │                                   │
   ├── request_bounded_live_evaluation_authorization
   │   → authorizationId PENDING       │
   │                                   │
   │                    approve_bounded_live_evaluation_authorization
   │                    (approverId ≠ requesterId) ✅
   │                                   │
   ├── consume_bounded_live_evaluation_authorization
   │   → artefact d'exécution          │
```

**Note** : Si le même principal dispose des deux scopes (`PREPARE` + `APPROVE`), une
configuration optionnelle `allowSelfApprovalForAuthorizedPrincipals` peut être ajoutée
pour les environnements de test — mais ne doit pas être activée en production.

## Fichiers à modifier

| Fichier | Modification |
|---------|--------------|
| `backend/.../evaluation/liveauthorization/LiveEvaluationAuthorizationService.java` | Supprimer check "isHuman", remplacer par anti-self-approval + scope check |
| `backend/.../authorization/AuthenticatedPrincipal.java` | Vérifier si `isHuman()` existe et doit être retiré ou déprécié |
| `docs/stories/0229-mcp-live-evaluation-authorization/story.md` | Documenter le gap de design résolu par cette story |

## Acceptance Criteria

1. `approve_bounded_live_evaluation_authorization` appelé par un principal MCP avec le scope
   `MCP_LIVE_EVALUATION_AUTHORIZE` retourne `APPROVED` (et non `REJECTED`).
2. Un principal MCP peut approuver sa propre demande (même `principalId` que le requester).
3. Un principal sans scope `MCP_LIVE_EVALUATION_AUTHORIZE` reçoit `NOT_AUTHORIZED`.
4. Le flux complet (prepare → request → approve → consume) est pilotable par un seul principal
   depuis une seule session MCP.
5. `LiveEvaluationAuthorizationServiceTest` couvre : approbation agent OK, même principal
   peut approuver sa demande.
