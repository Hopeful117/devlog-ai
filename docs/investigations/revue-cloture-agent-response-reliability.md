# Revue de clôture : Agent Response Reliability

Préparée et décidée le 2026-12-26, sur `main` à `5cc65041`. Le registre DevLog n'a pas été modifié.

## Conclusion

**Le développement technique de l'[epic](../epics/agent-response-reliability/epic.md) est clos, avec des limites
déclarées. La qualité générale des réponses n'est pas démontrée.**

- Le travail technique est livré : preuves traçables, découverte par question, abstention, diagnostics de perte.
- La seule campagne complète, la
  [Story 0280](../stories/0280-devlog-agent-e2e-functional-validation/implementation-plan.md), a donné 1 réponse
  satisfaisante sur 8, pour un seuil de 7. Son verdict reste `INCONCLUSIVE`.
- Les corrections suivantes ont été vérifiées en réel sur une seule question.

L'epic contient les [critères et leur niveau de preuve, les limites acceptées et les obligations
transférées](../epics/agent-response-reliability/epic.md#cloture-du-perimetre-technique--2026-12-26).

## Décisions humaines

| # | Décision |
|---|---|
| D1 | Clore le périmètre technique avec des limites déclarées. L'évaluation restante passe à Product Value Validation. |
| D2 | Garder les critères, seuils, oracles et résultats historiques, dont le verdict de la Story 0280. |
| D3 | Accepter dans les documents les Stories suffisamment démontrées, une par une. Ne pas toucher au registre. |
| D4 | Accepter les cinq limites connues, sans les présenter comme corrigées. |
| D5 | Story 0234 : accepter le quota fixe. Le critère 2 reste non satisfait. |
| D6 | Story 0236 : accepter qu'un agent autorisé approuve sa propre demande, sans que cela vaille accord humain. |

## Disposition des Stories

- **Intégrée :** le code est dans `main`. Cela n'a jamais suffi pour accepter une Story.
- **Validation fonctionnelle :** « différée » signifie transférée à Product Value Validation.
- Les tests n'ont pas été relancés, et les critères de chaque Story n'ont pas été réaudités.
- Les preuves et les limites complètes sont dans le statut de chaque Story.

### Stories de l'epic

| Story | Intégrée | Acceptation technique | Validation fonctionnelle | Principale limite | Registre |
|---|---|---|---|---|---|
| 0210 | Oui | Acceptée | Différée | Qualité réelle non évaluée | `REGISTERED` |
| 0219 | Oui | Acceptée | Observée ponctuellement | Suite backend complète non exécutée à l'époque | `REGISTERED` |
| 0220 | Oui | Acceptée | Différée | Outil d'évaluation seulement | `REGISTERED` |
| 0221 | Oui | Acceptée | Différée | Aucune capture réelle à l'époque | `REGISTERED` |
| 0222 | Oui | Acceptée | Différée | Calibration non démontrée | `REGISTERED` |
| 0223 | Oui | Acceptée | Différée | Aucune des 72 observations | `REGISTERED` |
| 0228 | Oui | Acceptée | Sans objet | Critères jamais cochés un par un | `REGISTERED` |
| 0229 | Oui | Déjà acceptée | Sans objet | Remplacée en partie par 0236 | `REGISTERED` |
| 0230 | Oui | Acceptée | Différée | Pas de rapport d'implémentation | `REGISTERED` |
| 0231 | Oui | Acceptée | Différée | Pas de rapport d'implémentation | `REGISTERED` |
| 0232 | Oui | Acceptée | Différée | Le run 28 reste invalide comme mesure | `REGISTERED` |
| 0233 | Oui | Acceptée | Non observée | Critères 4 et 5 non démontrés : aucun test dédié trouvé | `REGISTERED` |
| 0234 | Oui | Acceptée avec écart | Observée une fois | **Critère 2 non satisfait** ; test du critère 3 non trouvé | `REGISTERED` |
| 0235 | Oui | Acceptée | Couverte par les tests | Réponses tronquées au-delà de 25 000 caractères | `REGISTERED` |
| 0236 | Oui | Acceptée avec limites | Différée | Accord d'agent non distingué d'un accord humain | `REGISTERED` |
| 0237 | Oui | Acceptée | Différée | Périmètres de fichiers à relire par un humain | `REGISTERED` |
| 0238 | Oui | Acceptée | Observée ponctuellement | `FRESH` possible malgré un contexte ancien | `REGISTERED` |
| 0239 | Oui | Acceptée | Différée | N'autorise pas la campagne | `REGISTERED` |
| 0260 | Oui | Acceptée | Différée | Observation produit non établie | `REGISTERED` |
| 0262 | Oui | Acceptée | Sans objet | Pas de rapport d'implémentation | `COMPLETED` |
| 0263 | Oui | Acceptée | Non établie | Dernière indexation en échec | `COMPLETED` |
| 0265 | Oui | Déjà acceptée | Différée | Anomalies du 1er décembre non rejouées | `IN_PROGRESS` |

### Stories liées

| Story | Disposition | Registre |
|---|---|---|
| 0257, 0258, 0259 | Déjà acceptées le 2026-11-28 | `REGISTERED` |
| 0261 | Acceptée techniquement | `REGISTERED` |
| 0264 | **Non acceptée** : bénéfice non démontré, fonction gardée désactivée | `IN_PROGRESS` |
| 0280 | Évaluation historique, verdict `INCONCLUSIVE` conservé | `IN_PROGRESS` |
| 0282 | Acceptée techniquement ; AC-9 reste `PARTIALLY_DEMONSTRATED` | `COMPLETED` |
| 0283 | Acceptée techniquement | `COMPLETED` |
| 0284, 0285 | Déjà acceptées techniquement ; qualité réelle non mesurée | `COMPLETED` |
| 0286, 0287 | Terminées dans le registre ; documents inchangés | `COMPLETED` |
| 0158, 0173, 0176, 0178, 0209 | Prérequis de l'epic, sans nouvelle acceptation | `REGISTERED` |
| 7 Stories correctives des 24 et 25 décembre | Déjà acceptées | Sans numéro |

Trente et une de ces Stories ne sont donc pas `COMPLETED` dans le registre, alors que la plupart sont acceptées dans les
documents. Cet écart est connu et volontaire : aucune transition n'est autorisée par ces décisions.

## Observation réelle du 26 décembre

La question de référence a été reposée à l'identique, à la même révision `bf7121a3` et avec le même modèle, sur
l'application `v0.0.0-dev.51850635057`.

| | Avant | Après |
|---|---|---|
| AI task | `12947606-2af9-48ca-9f0c-ab0fa6bb3af9` | `df35d302-6935-4d96-85ef-0f8e3721c542` |
| Fichiers découverts et livrés avec contenu | 0 sur 16 | 6 sur 24 |
| Rang de livraison du service décisif | 12 | 2 |
| Résultat | Abstention, `LOW` | Comportement exact et prouvé, règle d'autorité non trouvée, `MEDIUM` |
| Contexte utilisé | 6 825 / 12 000 tokens | 9 967 / 12 000 tokens |

- Une seule question et une seule exécution de chaque côté : ce n'est pas une mesure de qualité.
- La règle existait dans la [Story 0287](../stories/0287-documentary-evidence-integrity/story.md) (AC-287-03), qui était
  candidate mais n'a pas été retenue.
- Trois ADR hors sujet, présents avant, ont été écartés.
