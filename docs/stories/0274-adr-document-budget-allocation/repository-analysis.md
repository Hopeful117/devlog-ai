# Story 0274 — Repository Analysis

Repository at `c51279f3`. DevLog preflight (`devlog_story_agent`, task
`4d26e8c6-c0a7-4cd0-a4d0-ebe754439eff`): `COMPLETED`, confidence LOW,
freshness `PARTIALLY_FRESH` (baseline `d5a12ce5`, coverage `c51279f3`). It
confirmed the configuration divergence and found no ADR or prior decision on
document budget allocation. Everything below comes from repository evidence.

## Budget configuration

| Property | `application.properties` | Compose (running backend) |
|---|---|---|
| `documents.max-selected` | 5 | 5 |
| `documents.max-characters-per-document` | 4,000 | 20,000 |
| `documents.max-total-characters` | 12,000 | 25,000 |

The Compose values come from commit `7ecc1680` (PR #245, 2026-11-25): "raise
per-document limit from 4 000 to 20 000 chars and aggregate limit from 12 000
to 25 000 chars so that story.md files (≈16 000 chars) and referenced ADR
documents are admitted". The running `devlog-backend` container has these
values (checked with `docker exec … env`). `DocumentBudgetPolicy`
(`document-body-budget-v1`) holds the three values; ADR-063 §42.7 requires
them to be configurable. ADR-079 governs the provider prompt budget layers;
it does not fix the document values.

## Admission path

`DocumentBodyCollector.collect`:

1. `stories = request.analysisContext().engineeringStories()`;
   `currentStory = stories.isEmpty() ? null : stories.getFirst()` (line 174,
   from Story 0118 `db50dfbe`; the question-only path was added by
   `b819995b`).
2. If `currentStory` has a path: read it whole (`DISCOVERY_MAX_CHARACTERS`),
   create the main `STORY_DOCUMENT` candidate, extract its ADR, Story and
   roadmap references as candidates.
3. Question-driven: lexical and semantic ADR candidates, RRF fusion
   (Story 0273 D2).
4. Sort with `DocumentPriorityComparator` (main Story 0, ADRs 1, other
   Stories 2, roadmap 3), keep the first `max-selected`.
5. `admitWithinBudget`: in order, `limit = min(maxPerDocument, remaining)`;
   read (prefix when larger, Story 0243 `TRUNCATED`); charge the retained
   length; `BUDGET_EXHAUSTED` once `remaining <= 0`.
6. Semantic floor retry (Story 0273 D3).

`RepositoryContextAdapter` (line 313) passes
`currentStory == null ? snapshot.engineeringStories() : List.of(currentStory)`,
and `resolveStory` returns `null` when `storyId` is `null`. A question-only
request therefore reaches the collector with every project Story, and the
first one becomes the main Story.

`KnowledgeSelectionServiceImpl` (line 442) infers a story-scoped context from
`engineeringStories().size() == 1`; D1 does not reuse that inference, since a
single-Story project would be misread.

## Evidence from the Phase B captures

- Every capture records 4 ADR admission reasons for 5 slots: the fifth slot
  is a non-ADR document admitted first (main Story priority).
- Example (frozen, first capture): fused order ADR-006 (8,095), ADR-065
  (12,206), ADR-049, ADR-047, ADR-002. ADR-006 `ADMITTED`, ADR-065
  `ADMITTED_TRUNCATED` although 25,000 − 8,095 > 12,206: about 5,000+
  characters were already charged before the ADRs.
- A replay with a 12,000-character leading Story reproduces 23 of 24 frozen
  admitted lists exactly.

## ADR corpus at `c51279f3`

85 ADRs; median 7,389 characters, p75 14,922, p90 24,865, max 62,530; 11
under 4,000, 46 under 8,000.

## Affected files (expected)

- `repositorycontext/ContextRequest.java`: explicit story scope.
- `repositorycontext/RepositoryContextEngine.java`: constructors (lines 84,
  172, 267, 270) pass the scope through.
- `projectcontext/RepositoryContextAdapter.java`: sets the scope from the
  resolved `storyId`.
- `repositorycontext/collector/DocumentBodyCollector.java`: main Story from
  the scope (D1); fair-share limit in `admitWithinBudget` (D2).
- Tests: `DocumentBodyCollectorTest`, `RepositoryContextEngineTest`,
  adapter test.
