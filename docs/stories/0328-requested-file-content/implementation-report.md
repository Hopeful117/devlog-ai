# Implementation Report — Story 0328

## Governance

- Authorization: the project owner answered "Oui, implémente" on 2027-01-01.
- Amends, for requested files only: Story 0282 AC-3 and Story 0283 AC-5.
- DevLog preflight: run `fd9fc4ca` (revision `81d6b7f5`, confidence `LOW`) established nothing about other
  consumers or tests; the analysis comes from the repository.

## What changed

- `SelectedFileContentEnricher`: requested files (named, or under a named directory) are delivered first, share the
  passage ceiling equally (smallest first, so unused room goes to the others) and are no longer held to the per-file
  ceiling. A file named itself still precedes the files of a named directory for the enriched-file slots.
- `RequestedFilePassages` (new): the whole file when it fits; otherwise the units chosen for the question, then the
  rest in document order. A supported unit is never split; other files are cut between whole lines.
- `RequestedFilesOnly` (new), set by `StoryContextPreparationService`: in an agent run with a question and requested
  files, text of other files takes no slot, character or token.

## Implementation decisions to review

- The agent run is marked with a thread-scoped flag, not a new parameter through the facade, adapter, service and
  engine. It is smaller, but implicit; it holds because context construction runs on the calling thread.
- A partial file carries status `TRUNCATED` and reason `REQUESTED_FILE_PARTIAL`.
- When an equal share cannot hold one complete unit of a file, that file may take what remains before the next ones.

## Replay

Enricher only, on the files of `trading-os` at `6b7567e7c73f34f561165902ce130ee4277b4d85`, budget 12000 tokens and
12000 characters. The rest of the pipeline also spends tokens, so this is not a deployed run.

| Requested | Before | After |
|---|---|---|
| `story.md` of Story 0237 | 622 | 11985 |
| directory of Story 0237 (4 files) | 2394 | 11989; the report includes its `Status` section |
| ADR-101, ADR-038, `bench.py` | 3965, ADR-038 misnamed, 0 | 3999, 3989, 4004 |

## Verification

`./backend/mvnw -f pom.xml -pl backend -am clean verify -o` with `MAVEN_OPTS=-Xmx768m`: 2783 tests, 0 failures, 0 errors, 5 skipped.
New tests: `RequestedFileDeliveryTest`, `StoryContextPreparationScopeTest`.

## Not verified

- No deployed agent run: the effect on answers is not observed.
- AI engine and frontend suites not run; neither was changed and the passage segment format is the same.
- The default budget of 6000 tokens may bind before the character ceiling.

## Correction after the first real run (2027-01-01)

The first run on the permanent installation failed with `PROMPT_CONSTRUCTION_FAILED` before any provider call: the AI
engine accepted projected passages only with status `COMPLETE`, and a partially delivered requested file is `TRUNCATED`.
The AI engine now also accepts `TRUNCATED` with reason `REQUESTED_FILE_PARTIAL`. The claim above that neither suite
needed to run was wrong: the passage format was unchanged but its status rule was not.
