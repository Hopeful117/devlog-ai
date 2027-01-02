# Story 0330 — Reserved place for documents in repository context selection

## Status

**IMPLEMENTED on 2027-01-02, awaiting human review. Not accepted.** The project owner authorized the Story and its
implementation on 2027-01-02, on the proposal below. Nothing is deployed. Not registered in DevLog.

**DevLog preflight:** run `7bd48cab` (revision `a90c8526`, confidence `LOW`) established no constraint on the selector.
The analysis comes from the repository at `a90c8526` and from the stored snapshot of task `c3bc77d3`.

## Problem

Story 0329 made the ADR and Story roots configurable. On `trading-os` (`42f3e848`, ADR index complete), the question
"Which ADRs and Engineering Stories govern how a trade plan is authorized by the Risk domain?" still delivers no
document: the five `ADR_DOCUMENT` candidates are rejected with `EVIDENCE_ITEM_BUDGET_EXCEEDED`.

## Cause

`BudgetedDiverseEvidenceSelector` gives `ADR_DOCUMENT` and `STORY_DOCUMENT` no reserved place. In the stored selection,
43 of the 60 items are taken before the ordinary rank pass:

| Pass | Items | Scores |
|---|---|---|
| Core knowledge floor | 10 registry Stories | 74–77 |
| Diversity | 1 diff, 1 commit, 1 fact | 94, 80, 58 |
| Knowledge floor | 2 registry Stories, 4 Insights | 58–74 |
| Relevant technical files | 12 source, 12 test files | 38–44 |
| Rank | 11 diffs, 6 commits | 76–90 |

The ADR documents score 58 to 64, and 90 candidates score above 64. The five documents the collector had admitted for
the question are therefore all dropped.

## Decision

A document floor runs after the requested files, only when the request has a question:

1. one `ADR_DOCUMENT`, then one `STORY_DOCUMENT`, then a second `ADR_DOCUMENT`, each the highest ranked that fits;
2. the existing gates apply: minimum relevance, category ceiling, item and token budgets;
3. documents use at most one third of the token budget, those already selected included;
4. the selection reason is `SELECTED_BY_DOCUMENT_FLOOR`.

Rejected: a higher item ceiling (no guarantee), a higher ADR score (changes the whole ranking), adding documents to the
aggregate knowledge floor (they would take the place of validated Insights).

No ADR change: ADR-063 leaves floors and ceilings to each consumer's composition policy.

## Effects

- The reserved documents take places, and tokens, from the ordinary rank pass. On the stored `trading-os` selection,
  computed and not replayed: two ADR documents replace two commits scored 76, for about 1,500 tokens more.
- With the default budget of 6,000 tokens, fewer documents fit than with 12,000.
- Without a question, or without document candidates, the selection is unchanged.

## Acceptance Criteria

1. Higher ranked evidence cannot starve documents of a question-driven selection.
2. Without a question, the selection is unchanged.
3. A document below the minimum relevance is not reserved.
4. Reserved documents stay within a third of the token budget.

## Out of Scope

Ranking, weights, ceilings and budgets; the 12 places taken by registry Stories; enabling lexical Story discovery
(`RETRIEVAL_STORY_LEXICAL_ENABLED`), without which `trading-os` has no `STORY_DOCUMENT` candidate. Whether the
delivered ADRs are the relevant ones is not measured.
