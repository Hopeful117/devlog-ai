# Story 0328 — Deliver the Text of Requested Files up to the Budget

## Status

**IMPLEMENTED on 2027-01-01, awaiting review.** The project owner validated D1 to D5, asked for this Story, then
authorized its implementation the same day. Not registered in DevLog. See `implementation-report.md`.

**DevLog preflight:** run `0cdd8a3f` (revision `81d6b7f5`, confidence `LOW`) retained only the one requested source
file and established no governing decision. The analysis below comes from the repository at `81d6b7f5` and from two
persisted tasks of the installation.

## Objective

A Story Context answer receives the text of the files the caller asked for, as far as the existing budget allows.

## Problem

Project `trading-os`, revision `6b7567e7c73f34f561165902ce130ee4277b4d85`, context budget 12000 tokens, passage
ceiling 12000 characters.

| Task or replay | Requested | Delivered |
|---|---|---|
| `76cc5875` | `story.md` of Story 0237 (28993 bytes) | 622 characters, 11378 released |
| `get_engineering_context` replay | the directory of Story 0237 (4 files) | 2394 characters, 9606 released |
| `85201618` | ADR-101 (69401 bytes), ADR-038 under a wrong name, `bench.py` | 3965 characters of ADR-101, none of `bench.py` |

## Causes

Paths are under `backend/src/main/java/com/hopeful117/devlogai/`.

1. `repositorycontext/enrichment/QuestionAwarePassageLocator.locateUnits` adds a unit only when it brings a new
   question term, an anchor or a table header, and stops there. Headings are never units. The real locator replayed on
   `story.md` yields 622 characters with a ceiling of 4000 as with 12000.
2. `repositorycontext/enrichment/RepositoryPassageUnits.identify` defines units for `.md` and `.java` only. Any other
   requested or discovered file gets `NO_COMPLETE_MATCHING_UNIT`.
3. `RepositoryContentPolicy.maxCharactersPerFile` (4000) cuts one file while the shared ceiling stays unused.
4. `storycontextanalysis/usecase/StoryContextAgentProjectionV1` removes the text of every passage outside the
   requested files. In `85201618` such files had taken 5 of the 6 enriched-file slots and 1866 characters.

The missing ADR-038 of `85201618` is a caller error (`REQUESTED_FILE_NOT_FOUND`): the file is `ADR-038.md`.

## Decisions

A **requested file** is a file named in the request, or under a directory named in the request.

- **D1 — Fill (validated).** A requested file that fits in its share is delivered whole. Otherwise the units chosen for
  the question come first, then the rest of the file in document order, headings included, up to the share. This
  amends Story 0282 AC-3, "Do not select or add content solely to fill the target", for requested files only.
- **D2 — Share (validated).** The 4000-character per-file ceiling no longer applies to requested files. They share the
  passage ceiling equally, and what one does not use goes to the others.
- **D3 — Partial text (validated).** A requested file without supported units is delivered whole when it fits, else as
  ranges of whole lines. This amends Story 0283 AC-5, complete units only, for requested files only. A partial file is
  marked partial.
- **D4 — Ceilings unchanged (validated).** The 12000-character passage ceiling, the token budget, the 6 enriched files
  and the provider input limit stay. Raising the character ceiling alone would not change the 622-character case.
- **D5 — Separate Story (validated).** Configurable ADR and Story roots per project: `DocumentCorpus` fixes
  `docs/decisions` and `docs/stories`, so `trading-os` (`docs/architecture/...`) gets no question-driven discovery of
  either. Deduced from the code, not replayed.

## Rules

1. In a Story Context Agent run that names files, text that the projection would remove takes no slot, character or
   token. Other consumers of the context keep their content. How Core tells them apart is to be established in the
   repository analysis.
2. Every delivered range stays exact: pinned revision, inclusive line numbers, ordered and non-overlapping segments, as
   projection `story-context-agent-projection/v3` already requires. Adjacent ranges are merged.
3. A file that is not delivered whole never reads as complete.
4. The selection is deterministic.
5. Requests that name no file, and files that were not requested, keep today's behaviour, apart from rule 1.

## Acceptance Criteria

Automated tests, on fixtures:

1. A single requested Markdown file larger than the ceiling fills at least 95 % of it; one smaller is delivered whole.
2. Several requested files share the ceiling as D2 says, and none of them gets nothing while slots remain.
3. A requested file without supported units is delivered, and is marked partial when it is not whole.
4. No passage text is removed by the projection after being counted against the budget.
5. The character ceiling and the token budget are never exceeded; identical inputs give identical ranges.
6. Without requested files, the selection is unchanged.

Replay with `get_engineering_context` or the locator, without a model call, at the revision above:

| Case | Today | Target |
|---|---|---|
| `story.md` of 0237 alone | 622 | at least 11500 characters |
| Directory of 0237 | 2394 | at least 11500 in total, and the report includes its `Status` section |
| ADR-101, `ADR-038.md`, `bench.py` | none of `bench.py` | at least 3500 characters each |

One real Story Context run on the first question, after deployment and with the owner's agreement, checks whether the
answer now says if Story 0237 was delivered. It is an observation, not a pass condition.

## Risks and unknowns

- More input per call: higher latency and plan quota, and less room in investigation mode.
- Filler text may dilute the relevant passages. The chosen units are kept first, but answer quality is not measured here.
- The token budget may bind before 12000 characters on an installation left at the 6000-token default.
- Whether the reader limits allow whole reads of every requested format is to be checked in the repository analysis.

## Out of Scope

Abstention rules (Story 0326), ADR and Story roots (D5), retrieval and ranking, discovery of files that were not
requested (a caller who wants the sibling reports of a Story names its directory), budget increases.
