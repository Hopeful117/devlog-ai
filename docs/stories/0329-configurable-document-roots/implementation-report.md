# Implementation Report — Story 0329

## Governance

- Authorization: the project owner answered "Oui, implémentez-la" on 2027-01-01 to the implementation of the Story and
  the ADR-080 amendment of D6. Merge, publication, deployment and embedding or model calls are not covered.
- Governing: ADR-080 (amended here), ADR-096.
- DevLog preflight: Story Agent task `815d83b4-5eee-4cae-bcd0-8e7c82d98d9f` (revision `73d8ac7c`). Accounting
  truncated, implementation details `NOT_ESTABLISHED`; the analysis comes from the repository.

## Database migration

**`V119__add_configurable_document_roots.sql` — the installation update must declare it.**

- `sources.adr_root`, `sources.story_root`: null means the default root.
- `retrieval_corpus_generations.document_root`: null means the default root.
- `project_administration_operations`: `operation` widened to `VARCHAR(32)`, checks recreated with
  `SET_DOCUMENT_ROOTS`.

## What changed

| Decision | Implementation |
|---|---|
| D1 | `DocumentRoots` per source, read through `DocumentRootsResolver`; checked when set and when read |
| D2 | MCP tool `set_source_document_roots` with a confirmation dialog; `register_project` takes optional `adrRoot` and `storyRoot` |
| D3 | `ADR-NNN-slug.md` accepted; duplicated numbers left out |
| D4 | The catalog skips with one warning per path; a heading without title takes the directory name |
| D5 | A configured root is never indexed automatically; the explicit start is unchanged |
| D6 | Amendment added to ADR-080 |

Rule 4 consumers: lexical discovery, Git inventory and digest, indexing queue, semantic retrieval, index status,
repository follow-up, relation-based delivery, requested files, Story catalog.

## Behaviour to review

- A root that was set and equals the default is stored: going back to `docs/decisions` also waits for an explicit start.
  A default root given when the project is added is not stored.
- Changing a root supersedes the candidate generation being built and marks its pending jobs stale.
- Semantic retrieval reports a generation of another root as
  `COVERAGE_ABSENT` or `COVERAGE_NOT_COMPLETE`, without a new reason code.
- Files with a duplicated ADR number are also left out under the default root (D3 applies to every project).
- Under the default Story root, the catalog no longer fails on a duplicated number or a mismatched heading.

## Verification

Run one suite at a time, `MAVEN_OPTS=-Xmx768m`.

| Suite | Result |
|---|---|
| Backend `clean verify` (PostgreSQL integration included) | 2804 tests, 0 failures, 5 skipped |
| MCP server | 271 tests, 0 failures |
| `ClientProjectAdministrationServiceTest`, added after the full run | passed |
| `tools/devlog_mcp/tests` | 177 tests, passed |
| AI engine `pytest` | 1263 passed |

New tests: `ConfigurableDocumentRootsTest`, `ConfiguredRootInventoryTest`, and added cases in the catalog, generation
lifecycle, project administration, project creation and MCP tool tests. One catalog test changed with D4: a heading
number mismatch is now skipped instead of throwing.

Read-only check of the file names of `trading-os` at `42f3e848` with Git: 119 ADR files match the new pattern with no
duplicated number; 316 numbered `story.md`, of which 15 share a number, which leaves 301.

## Not verified

- The four targets "on the installation": nothing was deployed and the permanent installation was not touched.
- The catalog of `trading-os` was not run. Its skipped count will exceed 15, because lettered and other non-numbered
  directories are reported too.
- Semantic ceilings (400 ADR chunks, 800 Story chunks) on `trading-os`: not counted; they may be exceeded.
- Relevance of discovery on `trading-os`: not measured.
- The frontend suite was not run: no frontend file or contract it reads changed.
- The symbolic link check when a root is set needs the local mirror and an imported revision; without them, only the
  check at read time applies.
