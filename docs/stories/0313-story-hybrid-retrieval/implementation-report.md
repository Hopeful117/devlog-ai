# Implementation Report — Story 0313

**Date:** 2026-12-26. **Accepted by the human project owner** the same day, after the merge of
[PR 492](https://github.com/Hopeful117/devlog-ai/pull/492). Nothing was deployed, indexed or activated, and no provider was called.

## Conclusion

- A question can now find a Story that shares no word with it, once Stories are indexed.
- Both corpora share one question vector. A provider failure leaves the Story 0311 result unchanged.
- ADR results are unchanged, on two real ADR corpora.
- Nothing is sent by default. Stories need their own switch, then an explicit start.

Everything was tested with a simulated provider. **This proves that the parts are connected. It says
nothing about search quality**, which S4 must measure. Nothing was validated on the installation.

## Repository state

- Branch `feat/0313-story-hybrid-retrieval`, from `de22aad2`. Merged into `main` as `bb215626`.
- Governing decisions: ADR-080 D15 to D20.
- DevLog preflight: `devlog_story_agent` was not called, because it uses an AI provider. Context
  comes from the repository.
- No database migration.

## Acceptance criteria

`Hybrid` is `StoryHybridRetrievalPostgresIntegrationTest`, over real Git repositories and PostgreSQL.

| ID | Result | Evidence |
|---|---|---|
| AC-1 | Met | Hybrid: `aStorySharingNoWordWithTheQuestionIsDeliveredFromItsFile` |
| AC-2 | Met | Hybrid: `failuresLeaveTheLexicalResult…`; existing Story 0311 tests with flags off |
| AC-3 | Met | Same test: no answer (quota), error, guard refusal, wrong space, missing index |
| AC-4 | Met | Same tests: one call at most, none without a usable index; `strictLookupDelivers…` |
| AC-5 | Met | ADR reference test, two real corpora, Hybrid: `theStoryChannelNeverChangesAdrCandidates` |
| AC-6 | Met | `StoryLexicalDiscoveryTest` |
| AC-7 | Met | Hybrid AC-1 test; `StoryDiscoveryIntegrationTest` |
| AC-8 | Met | Hybrid: `anAlteredChunkIsDropped…`; `StoryExcerptBuilderTest` |
| AC-9 | Met | `StoryCorpusNeverSentPostgresIntegrationTest`; Hybrid: `switchingOffStopsSending…` |
| AC-10 | Met | Hybrid: `anImportUpdatesAnIndexButNever…`, `aFailedFirstIndexIsRestarted…` |
| AC-11 | Met | Hybrid: `aRealSizeCorpus…`. See below |
| AC-12 | Met | Hybrid: `projectsStayIsolated…`; `CorpusGenerationLifecyclePostgresIntegrationTest` |
| AC-13 | Met | `AdrIndexingAccessModelTest`, `StoryIndexingControllerWebMvcTest`, `StoryIndexingActivationToolTest` |
| AC-14 | Met: 45 ms p95 | See below |
| AC-15 | Met | Hybrid AC-1 test reads the warnings and the full log output |

**AC-5 detail.** Candidates, order, distances and chunk hashes are byte-identical to the reference
recorded before Story 0312, on the ADR files of `e51a90cb` (252 chunks) and `a53625db` (277 chunks).

**AC-11 detail.** The real Stories of this branch were indexed with simulated vectors: 294
documents, 670 chunks, 670 simulated calls. This includes one test Story and the Story 0313 itself.
Changing one Story then sent one chunk. The committed test uses a generated corpus of the same size
(292 documents, 664 chunks).

**AC-14 detail.** Same real corpus, 5 questions asked 20 times, warm index. The question vector is
answered instantly by the double.

| Document collection | Median | p95 | Maximum |
|---|---|---|---|
| Story semantic channel off | 19 ms | 23 ms | 34 ms |
| On | 49 ms | 62 ms | 83 ms |
| **Added** | **30 ms** | **45 ms** | **57 ms** |

## Differences from the validated design

1. **Readiness has one more line, `TRANSMISSION_AUTHORIZATION`.** It never blocks. It reminds that
   software cannot check the human authorization required by D20.
2. **Status has one more field for Stories, `explicitStartRequired`.** The design asked for this
   information without naming a field. The ADR response does not contain it.
3. **ADR and Story tools share their token and project checks** in one internal class. ADR tool
   names, texts and calls are unchanged.

## Existing tests changed

| Test | Reason |
|---|---|
| `StoryCorpusNeverSentPostgresIntegrationTest` | Announced by the design: also turns the Story semantic flag on |
| `DocumentBodyCollectorTest` | The ADR search now receives the corpus and the shared question vector |
| `StoryDiscoveryIntegrationTest` | One test replaced. It proved that Stories never reach semantic search; it now proves that both corpora share one vector |
| `StoryDiscoveryPipeline` (test support) | Can run over an indexed repository with the real semantic search |
| `StoryLexicalDiscoveryTest`, `StoryExcerptBuilderTest` | New parameter; new cases |
| `RetrievalCaptureServiceTest` | Two trace fields, absent from JSON while the channel is off |
| `AdrActivationReadinessServiceTest`, `AdrIndexingStatusServiceTest`, `AdrIndexingAccessModelTest` | Corpus parameter; new Story cases |
| `RetrievalIndexingQueueProcessorGateTest` | Policy constructor |
| `ComposeRetrievalDefaultsTest` | Three new disabled or default settings |
| `ServerInfoResourceTest` (MCP server) | Two read tools and one start tool added to the list |

## Validation

| Suite | Result |
|---|---|
| Backend, `mvnw -pl backend -am clean verify` | 2,642 tests, 0 failures, 5 skipped |
| MCP server, all its tests | 262 tests, 0 failures |
| Release tooling, Python | 316 tests, 0 failures |
| Standalone tooling, Python | 969 tests, 0 failures |
| Real ADR corpora, before and after | Identical |

**CI does not run the MCP server tests.** They were run locally.

## Limits

- **Search quality on Stories is unknown.** Weights and distances come from ADRs.
- **Shared quota.** If Story indexing suspends the provider quota, ADR questions also fall back to
  lexical search, with a typed reason.
- **Import during a first index.** If Stories change while the first index is being built, that index
  ends on the older content. It is refused for the new revision until the next import or an explicit
  start. The search reports `COVERAGE_REVISION_MISMATCH`.
- **A failed update** is tried again at each import, as for ADRs. This can repeat some calls.
- **Standalone installation.** Its compose file passes no Story setting. This was left out by
  decision and is a prerequisite of S4.
- Shared Java classes keep their ADR names (`AdrCandidate`, `AdrIndexingAdminService`). Renaming them
  would hide the behaviour change in the diff.

## Not done

Deployment, real indexing, transmission of Stories, activation, S4. Each needs
its own authorization.

## Readiness

ACCEPTED — 2026-12-26, by the human project owner.
