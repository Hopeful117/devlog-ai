# Bugfix — Accented words are cut into fragments that match unrelated evidence

## Status

Accepted by the human on 2026-12-25 and merged into `main` as `a01b30e2`
([PR 485](https://github.com/Hopeful117/devlog-ai/pull/485)). The known limitations
were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. It resolves the word-splitting limitation named by the
[discovery relevance correction](../bugfix-discovery-relevance-delivery/story.md).

## Problem

A question containing accents favours unrelated evidence. The French word
"diffère" becomes the search term `diff`, which matches every commit-diff file.
"relevé" becomes `relev`, and "étude" becomes `tude`.

## Cause

Words were split with `[^a-z0-9]+`, so an accented letter counted as a separator.
A second effect came from Unicode: "è" can be stored as one character or as "e"
followed by a combining accent. The two forms gave different fragments.

The rule existed in four places:

| Place | Used for |
|---|---|
| `IntentTerms` | Content allocation, passage location, choice of facts and observations |
| `DeterministicEvidenceRanker` | Ranking by question and guidance words |
| `RequestedScopeRelevance` | Question-driven discovery and requested-file scores |
| `KnowledgeSelectionServiceImpl` | Guidance boost for facts and observations |

The third one matters most: the fragment also raised the discovery score that
ranking and allocation now reuse.

## Correction

- `IntentTerms` keeps accented letters inside their word and is now the only
  splitting rule for these four places.
- Terms and the text they are compared with are lower-cased and put in the same
  composed Unicode form (NFC).
- `RequestedScopeRelevance` also recognizes accented letters when it splits
  camelCase names. Otherwise `libelléCommande`, previously cut at the accent, would
  have become a single word.

Accents are not removed: "diffère" and "differe" remain different words. Nothing
changes for ASCII text. Weights, budgets, thresholds, priorities, contracts and
delivered content are unchanged. Paths, references and revisions compared exactly
do not use this normalization.

## Left unchanged

- `AdrDocumentDiscoveryIndex` already handles accented words.
- `ProjectHistorySearchServiceImpl` and `SharedEvidenceRetrievalBoundaryImpl` have
  the same splitting rule, but serve the explicit commit search, with its own
  query contract.
- `InsightSimilarityService`, `TrustedKnowledgeDuplicateAuditService` and
  `ProjectStateProposalNoiseReducer` compare texts to find duplicates. They do not
  select evidence for a question.

## Acceptance criteria

1. An accented word produces no ASCII fragment.
2. A relevant accented word contributes to ranking, discovery and allocation.
3. Equivalent Unicode forms give the same result.
4. ASCII terms, identifiers, contractions and camelCase names behave as before.
5. The discovery score is still passed on; weights, budgets and priorities do not
   change.

## Evidence

- Ten of the new tests fail on the previous code and pass with the correction.
  The tests for ASCII terms and symbols pass on both.
- `QuestionDiscoveryRelevanceDeliveryTest` follows an accented question through the
  real collector, ranker, selector and enricher. The matching file scores 56
  instead of 40 and comes first, and a commit-diff file gets no discovery score.
- Backend `verify`: 2,532 tests, 0 failures, 2 skipped. This run includes
  `Story0282PassageDeliveryIntegrationTest`, normally skipped, with the mock
  provider.

## Known limitations

- A question typed without accents does not match accented text, and the reverse.
  A fragment sometimes bridged the two by accident; it no longer does.
- Matching is still by substring: the term `diff`, when really asked, also matches
  "diffère".
- Common accented words such as "même" or "après" are not in the list of ignored
  words. They now count as terms, as "cette" already did.
- The explicit commit search still splits words at accents.
- The effect on a real agent answer is not demonstrated.
- The retained installation does not have this change until a later grouped update.
