# Implementation Report — Story 0312

**Date:** 2026-12-26. **Accepted by the human project owner** the same day, after the merge of
[PR 491](https://github.com/Hopeful117/devlog-ai/pull/491). Nothing was deployed, indexed or
activated, and no provider was called.

## Conclusion

- One corpus can no longer delete or replace the index of another one.
- The previous index stays usable while a new one is built, and after that build fails.
- An index is used at any revision where the indexed documents are identical.
- ADR results are unchanged at the indexed revision, on two real ADR corpora.
- No production path can schedule or send a Story file.

Everything was tested with a simulated provider. **Nothing was validated on the installation**, and
nothing here proves that its ADR index works again.

## Repository state

- Branch `feat/0312-corpus-document-index`, from `217b8ad7`. Merged into `main` as `de22aad2`.
- Governing decisions: ADR-080 D16, D17, D18, D20.
- DevLog preflight: `devlog_story_agent` was not called, because it uses an AI provider. Context
  comes from the repository.
- The mechanical rename is a separate commit from the behaviour change.

## Acceptance criteria

| ID | Result | Evidence |
|---|---|---|
| AC-1 | Met | `corporaCompleteFailAndPurgeIndependently`, both directions |
| AC-2 | Met | `failedCandidateLeavesTheActiveGenerationIntact`, `interruptedCandidateResumes…` |
| AC-3 | Met | `searchesDuringActivationsNeverSeeAPartialGeneration`, with concurrent searches |
| AC-4 | Met | `CorpusDigestServiceTest`, `changedCorpusIsRefusedWithBothRevisions…` |
| AC-5 | Met | `eachCorpusSeesOnlyItsOwnChanges` |
| AC-6 | Met | `identicalCorpusServesAnotherRevision…`, `candidateSurvivesUnrelatedImports…` |
| AC-7 | Met | `unavailableDigestNeverFailsScheduling`, collector tests |
| AC-8 | Met | `CorpusGenerationMigrationPostgresTest` |
| AC-9 | Met | See below |
| AC-10 | Met | `replacementWithUnchangedContentMakesNoProviderCall` |
| AC-11 | Met | `corporaCompleteFailAndPurgeIndependently`, `storyCeilingsAreSeparate…` |
| AC-12 | Met | `StoryCorpusNeverSentPostgresIntegrationTest`. See the project-wide limit below |
| AC-13 | Met | `projectsSourcesAndVectorSpacesStayIsolated` |
| AC-14 | Met | Existing status tests and MCP tool tests; two optional fields added |
| AC-15 | Met after a fix: 11 ms p95 | See below |

**AC-9 detail.** The reference was recorded and committed before any code change, then replayed on
the ADR files of `e51a90cb` (252 chunks) and `a53625db` (277 chunks), with synthetic vectors.
Candidates, order and distances are byte-identical, as are chunk texts and hashes. For the chunk
comparison, the renamed Java class name in the dump was put back before hashing.

**AC-15 detail.** Measured on a local clone of this repository, 300 commits, without cache.

| Check | p95 before the fix | p95 | Maximum |
|---|---|---|---|
| ADR, one digest | 83 ms | 11 ms | 14 ms |
| ADR, two digests (migrated index) | 153 ms | 18 ms | 23 ms |
| Story, one digest | 91 ms | 15 ms | 22 ms |
| Story, two digests | 159 ms | 30 ms | 36 ms |

The first measurement failed the criterion. Git itself takes less than 3 ms per command. The rest
came from existing cleanup code that listed every process of the machine after each command, even
a finished one. It now does so only when Git is still running. A new test checks that a blocked Git
process is killed at the deadline. Equal revisions need no Git read at all, which a test proves.

## Differences from the validated design

The owner accepted the Story with these differences.

1. **The scoped search is now exact.** The design assumed `VectorQueryIsolation` was enough for two
   corpora in one approximate index. It is not: when PostgreSQL chose that index, a test with 20
   ADRs and 900 nearer Story chunks returned no ADR. The query now ranks all chunks of the scope,
   at most 800. PostgreSQL already chose the exact plan by default, but nothing guaranteed it.
2. **One more omission reason, `ACTIVE_GENERATION_CHANGED`.** It appears when the active index
   changes again during the single retry.
3. **One more optional status field, `supersededChunks`.** It shows storage kept by replaced
   candidates, a risk listed in the design.
4. **Error texts of the Git reader no longer say "ADR"**, because it now serves two corpora.
5. **The space check runs before the revision check.** When both fail, the reported reason is now
   the vector space.

## Existing defect fixed

When the last document of an index failed, the index stayed `IN_PROGRESS` forever. It now becomes
`INCOMPLETE`. An index that was finished but not activated is activated at the next schedule.

## Existing tests changed

| Test | Reason |
|---|---|
| `RetrievalDocumentPostgresIntegrationTest` | New table, corpus column and method name. Changed-space test reads the candidate. One test renamed: a stale generation cannot replace the current candidate (D17) |
| `ChunkedDocumentIndexingPostgresIntegrationTest` | Generation helper; renamed |
| `RetrievalIndexingQueueProcessorGateTest` | Selection is now fair between queues, no longer strictly by age |
| `SemanticAdrCandidateOmissionTest` | Generation and digest mocks; three new cases (D18) |
| `DocumentChunkPlannerTest`, `AdrMarkdownChunkerTest`, `RepositoryDocumentInventoryTest` | Corpus or version parameter; one new timeout test |
| `AdrIndexingStatusServiceTest`, `AdrActivationReadinessServiceTest` | Generation repository; new fields |
| `AdrActivationReadinessControllerWebMvcTest`, `AdrIndexingPlanControllerWebMvcTest` | Signatures or class names only |
| `DocumentaryContextCoreHttpIntegrationTest` (MCP server) | Its fixture creates an active ADR generation instead of a coverage row |
| `test_historical_migration.py` | Number of migrations, 113 becomes 114 |
| `AiUserConfigurationPostgresIntegrationTest` | Schema version 113 becomes 114 |

## Validation

| Suite | Result |
|---|---|
| Backend, `mvnw -pl backend -am clean verify` | 2,609 tests, 0 failures, 5 skipped |
| MCP server, all its tests | 258 tests, 0 failures |
| Release tooling, Python | 316 tests, 0 failures |
| Standalone tooling, Python | 969 tests, 0 failures |
| Real ADR corpora, before and after | Identical |

**CI does not run the MCP server tests.** The first local run failed to compile, because one test
used the removed coverage class. It was fixed here, but CI would not have reported it.

## Limits

- **Going back means restoring the backup** taken before the update, as accepted in the design.
- An `INCOMPLETE` candidate is tried again when a new revision is imported, even with identical
  content. This is today's behaviour. It can repeat provider calls for the documents that failed.
- Rows describing replaced generations are kept. Their documents and chunks are deleted.
- When the project-wide channel is enabled, it shares the worker fairly with ADRs.
- The project-wide channel, disabled by default, can still send Stories **registered in the DevLog
  database**. This existed before and is out of scope. AC-12 covers Story files of the repository.
- Vectors in these tests are synthetic. Search quality on Stories is not measured (S3).

## Not done

Deployment, migration of the installation, ADR indexing, Story indexing, S3 and
S4. Each needs its own authorization.

## Readiness

ACCEPTED — 2026-12-26, by the human project owner.
