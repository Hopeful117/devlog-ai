# Implementation Report — Story 0325

Readiness: **READY_FOR_HUMAN_REVIEW**. Branch `story/0325-story-context-current-revision`, base `47300098`.
Delivered by pull request after the owner authorized commit and push; not merged.

## Governance

Authorized Story 0325, D1 to D3. Analysis and plan approved by the project owner on 2026-12-31. Supersedes part of
design point 2 of Story 0242. ADR-062 D15 is unchanged.

## What changed

- `RepositoryContextAdapter`: without a requested revision or Story target commit, the current revision of the source is
  used. The analysis target revision is no longer read. Requested files are checked against the checked-out revision.
- `RepositoryRevisionScope`: new `missingRequestedFiles`.
- `RepositoryContextEngine`: `REQUESTED_FILE_NOT_FOUND:<path>`, at most 32, then
  `REQUESTED_FILES_NOT_FOUND_OMITTED=<n>`. Outside the cap of 8 collector diagnostics.
- MCP: one sentence of the `devlog_story_agent` `revision` description, and its test. The plan announced Java Core only;
  this is the documentation step applied to a tool description.
- Documentation: `AGENTS.md` §15 rule 8, `docs/architecture.md`, a note in Story 0242.

## Verification

| Command | Result |
|---|---|
| `./backend/mvnw -pl backend -am clean verify -B` | 2770 tests, 0 failures, 5 skipped |
| MCP server tests | 266 tests, 0 failures |
| `git diff --check` | clean |

## Acceptance criteria

| Criterion | Evidence |
|---|---|
| 1, 2 — failed or older analysis is ignored | The adapter no longer reads analyses; unit test on the baseline case |
| 3 — a new commit is visible | Follows from `synchronize(source, null)`; **no test with a real Git repository** |
| 4 — requested revision and Story commit keep priority | Existing and adapted unit tests |
| 5 — warning in the model input and response | Tested for `accounting.warnings`; `freshness.warnings` relies on existing mapping |
| 6 — mixed request completes | Presence check tested; **no end-to-end run** |
| 7 — present path never warned | Unit test |
| 8 — unreachable source: failure, no task | Adapter and service unit tests |

## Code review (self-review, no independent reviewer)

No defect found in the diff. Points to look at:

- A path is "present" if it exists in the cleaned working tree. A symbolic link counts as present, a path through a
  linked directory or under `.git` as absent.
- Documentary context now carries the warning too.
- `SOURCE_ANALYSIS_TARGET` is no longer produced and stays for stored snapshots.

## Known limitations

- Semantic ADR and Story discovery may be omitted more often at the current revision (accepted in the analysis).
- Not verified: whether the MCP response size bound can drop a warning.
- The two `trading-os` requests were not replayed. The installation still runs `2a442ebe`: nothing changes for users
  before this is merged and deployed.
- Grounding failures on uncited `NOT_ESTABLISHED` summaries and incomplete provider responses remain (lots 2 and 3).

## Vault outcome

Vault not consulted (unavailable). No vault action.

Documentation update: done, see above.
