# Story 0282 — Implementation Plan

## Status and Authorization Boundary

**OWNER ACCEPTED; IMPLEMENTATION IN PROGRESS — canonical registration and lifecycle read-back complete.**

Human decisions D1–D9 are integrated here and in the Story. Provider-free
implementation is authorized. No provider call, campaign, configuration/
budget change, deployment, completion/acceptance transition, or Git integration
is authorized.

- DevLog Story ID: `49e7fc71-add0-4cf6-be48-255614e81323`.
- Canonical status: `IN_PROGRESS`, read back after start.
- Exact base commit: `21831e07fa51f830765dc3736ebaa17e59342ba7`.
- Preflight reused: task/snapshot
  `0b43f63c-0596-40a0-96fc-f5631880fc69`, same base revision; stale/partially
  fresh, truncated and low-confidence. No new generation was requested.
- Current delivery assessment: **implementation evidence is ready for human
  acceptance review, subject to the limitations recorded below**. AC-1–AC-8,
  AC-10 and AC-11 have provider-free test evidence. AC-9 has a historical
  same-checkout comparison and independent generic-content preservation
  coverage; it is not a claim that every possible non-target artifact was
  regression-tested. No model use or provider usage is observed.

### Execution checkpoint — 2026-12-04

- Historical checkpoint retained for traceability; it is superseded by the
  final verification below.

### Execution checkpoint — provider-free scenarios, 2026-12-04

- Earlier checkpoint retained for traceability and superseded by the final
  historical comparison below. In particular, its Q7 request-size capture
  (36,450 bytes / 9,112 estimated tokens) is not the final measurement; the
  final comparative capture is 36,326 bytes / 9,081 estimated tokens.
- Integrated Q5 bis, Q8 bis, independent synthetic and Q7 scenarios all pass
  through the Java projection/prompt path to an in-memory AI Engine mock
  boundary. No external provider is called; model use remains `UNKNOWN`.
- Q5 bis serialized 2 passages / 1,113 passage characters (1,119 UTF-8 bytes);
  both historical expected-marker groups are present. Captured serialized
  request: 34,695 bytes; local `characters/4` estimate: 8,673 tokens.
- Q8 bis serialized 5 passages / 3,504 characters (3,520 UTF-8 bytes); the
  ADR, production-validator and test-assertion markers are each found in their
  corresponding source passage.
  Captured request: 49,944 bytes; local estimate: 12,482 tokens.
- Q7 serialized 2 passages / 2,018 characters (2,020 UTF-8 bytes). The Core
  relation map is empty and no `CAUSED_BY` relation is projected. This proves
  no causal edge is manufactured by co-presence; it does not claim model use.
  Captured request: 36,450 bytes; local estimate: 9,112 tokens.
- Independent synthetic case serialized 1 passage / 253 characters and both
  expected markers; it demonstrates generalization, not incremental proof gain.

### Final provider-free verification and historical comparison — 2026-12-04

The comparison uses identical fixture questions, artifact sets, pinned
repository revision and 12,000-token ceiling. “Old” is the executable
pre-change checkout at `21831e07fa51f830765dc3736ebaa17e59342ba7`; “current”
is this implementation. Request sizes are exact UTF-8 bytes at each harness
boundary. Token counts are only `ceil(characters / 4)` local estimates, not
tokenizer/provider measurements.

| Scenario | Selected artifacts (old/current) | Old artifacts with text / chars / request bytes / token estimate | Current passages / chars / request bytes / token estimate | Expected proof in old → current |
|---|---:|---:|---:|---|
| Q5 bis | 2 / 2 | 0 / 0 / 30,910 / 7,728 | 2 / 1,113 / 34,695 / 8,673 | report proof absent → report and Story proof present |
| Q8 bis | 5 / 5 | 3 / 12,000 / 52,828 / 13,207 | 5 / 3,504 / 49,944 / 12,482 | three expected proof groups absent → all three present in their source passages |
| Q7 negative | 2 / 2 | 1 / 4,000 / 35,604 / 8,901 | 2 / 2,018 / 36,326 / 9,081 | required distinct relation proof absent → passages present; Core relation map remains empty |
| Independent synthetic | 1 / 1 | 1 / 253 / 28,635 / 7,159 | 1 / 253 / 29,371 / 7,343 | both markers present → both remain present (no incremental proof gain) |

These are measures of selected text and serialized mock request, not
semantic-answer quality. Q7’s delivered evidence and empty relation map do not
establish that a model abstained. The synthetic fixture confirms generic
operation only. `SelectedFileContentEnricherTest.smallPassageReleasesUnusedReserveToGenericSelectedContent`
verifies that a non-target selected artifact retains its complete body while
passage reserve is used/released. This is bounded evidence, not an exhaustive
regression campaign over every repository artifact.

Final focused backend validation: 68 tests, 0 failures/errors/skips, including
locator, selected-content allocation, path security, V3 projection, ledger and
the four mock-boundary scenarios. Full AI Engine pytest completed successfully.
`StoryContextCoreIntegrationTest` with `q1.core.fullPython=true`: 11 tests,
0 failures/errors/skips, including both previously conditional full-Python
tests. Its first rerun failed only because a diagnostic export attempted to
overwrite four existing `/tmp/opencode/python-*.json` artifacts; rerunning
without diagnostic export passed. No source change was made for that harness
collision.

### Acceptance evidence matrix

| Criterion | Evidence / status |
|---|---|
| AC-1 | PASS — deterministic bounded locator, generic synthetic fixture and focused locator tests. |
| AC-2 | PASS — same path at revisions A/B exercised concurrently; exact text and passage revision remain isolated. |
| AC-3 | PASS — recoverable 25% reserve, release/borrowing, saturation and complete generic-content preservation tests; ceilings asserted. |
| AC-4 | PASS — Core projection checks requested path, canonical reference/path/revision coherence, provenance, trust and authorized reference; out-of-scope and mismatched reference-path content are withheld. Python repeats defensive scope/revision checks. |
| AC-5 | PASS with boundary distinction — bounded ledger stages and aggregates are tested; Core records serialization as `NOT_OBSERVED_IN_CORE`, while mock capture independently observes serialized presence. No model-use claim. |
| AC-6 | PASS — v1/v2 fixtures remain accepted; V3 strict fields, ranges, path scope, mixed-version and invalid revision checks fail closed. |
| AC-7 | PASS — exact in-memory mock request capture; no external provider, raw-payload persistence or model-use inference. |
| AC-8 | PASS — Q5 bis, Q8 bis, synthetic, Q7, concurrent revisions, traversal/security, out-of-scope, budget/allocation, trust/reference, compatibility and mock-boundary tests. |
| AC-9 | PARTIALLY_DEMONSTRATED — historical before/after table uses the same pinned fixture inputs and effective ceiling; generic non-target preservation has a focused test. Historical redundant-volume figures, broad complementary-evidence regression coverage, and actual provider consumption remain unmeasured and are accepted as an explicit reservation for technical integration only. |
| AC-10 | PASS — Q7 remains `NOT_ESTABLISHED`; projection has no causal edge; model use remains `UNKNOWN`. |
| AC-11 | PASS — no provider/configuration/budget/ranking/Story 0280/Epic closure/lifecycle/Git integration changes; Story 0280 remains `INCONCLUSIVE`. |

Story lifecycle remains `IN_PROGRESS`. This is an implementation readiness
assessment only; human acceptance remains a separate decision.

### Human technical acceptance with reservation — 2026-12-04

The owner accepted the technical implementation for integration with the
following explicit disposition:

- **Accepted:** AC-1–AC-8, AC-10 and AC-11, on the provider-free evidence
  recorded in this plan.
- **AC-9:** remains `PARTIALLY_DEMONSTRATED`; it is not upgraded to a complete
  pass. The accepted reservation covers the missing historical quantified
  redundant-volume measurement, limited complementary-evidence regression
  coverage, and absence of actual provider-consumption measurements.
- Across the four evaluated scenarios, local token estimates total 36,995
  before and 37,579 after: **+584 estimated tokens (+1.58%)**. This aggregate
  is local, scenario-limited, and not representative of provider consumption
  or exhaustive economic efficiency.
- Deeper economic characterization is deferred to the Epic's Product Value
  Validation roadmap axis. No additional measurement campaign or optimization
  is authorized within Story 0282.
- This is `TECHNICAL_IMPLEMENTATION_ACCEPTED_WITH_RESERVATION`, a documentary
  decision only; it introduces no lifecycle status and does not alter any
  acceptance criterion. Story 0282 remains `IN_PROGRESS` until integration
  and a separate human closure decision. Story 0280 remains `INCONCLUSIVE`;
  official Epic closure criteria remain unchanged.

## Accepted Design Decisions

1. **Core-only passage selection.** Evolve existing selected-content
   allocation/enrichment and document-content path; do not add a retrieval
   service, index or AI Engine source reader.
2. **Pinned input set.** Passage candidate set is strictly the already selected
   and authorized Core evidence at one `RepositoryRevisionScope`.
3. **Deterministic, context-preserving locator.** Score bounded windows from
   question/intent terms, symbol names, Markdown titles/headings and local
   content. Exact phrase/symbol hits outrank distinctive term coverage; ties
   resolve by current evidence allocation/rank, then canonical
   path/reference/start line. Preserve a whole branch/assertion/method or
   coherent document section and enough surrounding context to avoid ambiguity.
   Merge overlaps. No embeddings, LLM, oracle IDs or fixture path special cases.
4. **Recoverable allocation target.** The initial target is 25% of the
   effective existing context budget, rounded down. It is not a rigid partition:
   unused capacity returns to general context and passages may use available
   general capacity above the target. No irrelevant content is added to fill
   the target. All existing item/token/character/projection/provider ceilings
   remain hard limits. Evictions are deterministic and accounted; important
   existing evidence and protected trust/knowledge floors are not systematically
   sacrificed for passage text. If useful passages cannot fit safely, record
   the loss, never enlarge a limit. The 25% is a starting hypothesis, not an
   optimum; no percentage-optimization campaign.
5. **Single text representation.** Carry range text once through existing
   content text and add exact line range(s), source revision, artifact kind and
   selection reason as metadata. Do not repeat text in range objects or in a
   separate prompt appendix.
6. **Contract gate before evolution.** First test whether existing typed
   contracts express multiple exact ranges and stage outcomes unambiguously,
   with one text copy. Opaque JSON permissiveness or undocumented string
   metadata does not count as a typed contract. If a correct versioned wire
   shape requires it, add projection v3 / `sca/v3` across Core and strict AI
   Engine schema. Keep v1/v2 snapshots immutable and readable, and do not
   redesign general SCA.
7. **Bounded loss accounting.** Reuse `ContextLossLedger` for available,
   selected, localized, admitted, evicted, projected and serialized outcomes;
   add only necessary fields/version and preserve historical readers. Reuse
   InteractionTrace identities/fingerprints and non-secret status metadata; do
   not persist raw prompt/provider payloads.
8. **Provider-free proof.** Capture the constructed serialized input in memory
   at an AI Engine mock-provider boundary. Assert passage bytes, range,
   revision and trust metadata; no external provider call and no prompt
   artifact written to disk/logs.

Decisions 1–8 above incorporate the owner's accepted direction. D9 restrictions
are repeated in the execution/validation gates below.

## Incremental Implementation Sequence (conditional on approval)

### Phase 0 — Reconfirm gates and baseline

- Re-read the approved Story, ADRs and repository status at the authorized
  implementation SHA.
- Do not launch another DevLog generation; reuse the completed preflight at
  this exact base revision and report its freshness/truncation limitations.
- Record the complete effective budget values and current deterministic
  behavior for the provider-free fixtures without calling a model/provider.
- Verify existing readers are pinned by resolved revision and identify all
  separate document/file/prompt budget owners.
- Stop if the scope has changed, contracts conflict, or a required budget is
  unknown and the change cannot fail closed.

### Phase 1 — Characterize existing content and outcomes

- Add/adjust provider-free tests for existing source, test and Markdown
  selection, current prefix behavior, content status and bounded allocation.
- Establish baseline metrics on the same pinned fixtures: selected artifacts,
  current text characters, redundant representation, serialized request size,
  token estimates, and existing loss reasons.
- Keep Q5/Q8 oracle identity in test/evaluation input only; assert generic
  behavior by expected passage markers and exact source ranges.

### Phase 2 — Locate and allocate passages in Core

- Extend `SelectedContentAllocationPolicy`/`SelectedFileContentEnricher` and
  existing document handling as justified by tests; pass the actual request
  question through existing `ContextRequest` rather than reconstructing it in
  Python.
- Use `SecureRepositoryContentReader` and the existing revision-keyed
  workspace. Determine candidate line windows on complete pinned text before
  truncation, using bounded deterministic term/symbol/title matching.
- Start with a recoverable 25% allocation target within the existing effective
  context ceiling. Let unused reserve flow to general context; let passages
  consume general capacity still available above the target. Do not add content
  to fill either pool. Keep high-importance existing evidence and protected
  floors using current selection semantics. Only evict/compact lower-value
  redundant text deterministically and record the reason. If there is no safe
  room, record loss rather than violating a floor or ceiling.
- Preserve fail-closed path security, existing `AdrExcerptBuilder` behavior,
  candidate retrieval, ADR weights/admission, S4 and all external settings.
- If selected candidates cannot be read safely or pinned, emit
  `UNAVAILABLE`; do not fall back to a different revision or workspace.

### Phase 3 — Carry range and authorization metadata

- Evolve the internal content value and Core mapper to preserve the source
  revision, exact inclusive line range(s), artifact kind and selection reason.
- Check reference, path, source, revision, line range, trust tier and
  authorized reference together at projection construction. Validate that the
  text in each range is exactly the text serialized.
- First perform a provider-free contract compatibility spike against the
  internal content record, public Engineering Context content, extraction
  metadata, SCA v1/v2 and AI strict schema. Record why a current typed
  representation is sufficient or insufficient; do not use opaque JSON or
  encoded strings to bypass a version boundary.
- Add only required additive fields to the Core-owned Agent projection and,
  only if a real consumer needs it, public Engineering Context.
- If correct range/outcome data requires a new Agent wire shape, add v3/sca/v3
  support to Java generation,
  Python strict model/prompt validation, callback identity/version checks and
  contract fixtures. Preserve immutable v1/v2 snapshots and readers.
- Extend `ContextLossLedger` with bounded outcomes for rendered, not selected,
  evicted by budget, unavailable, and scope/authorization rejection. Maintain
  aggregate counts after detail overflow and compatibility with historical
  ledger versions.

### Phase 4 — Prove serialized delivery without an external provider

- Run the real Java serialization/prompt-construction path to the configured
  mock provider using a capture double.
- In-memory capture at the exact serialized request boundary asserts passage
  text byte-for-byte, reference, revision, range, trust tier and single
  occurrence in the request intended for a provider simulator.
- Assert capture ends at `PASSAGE_SERIALIZED`; no assertion or status says
  `MODEL_USED` or `EXTERNAL_PROVIDER_DELIVERED`. Persist only bounded
  metadata/fingerprints under existing retention policy; do not save captured
  text.
- Confirm final serialized request and estimates fit current preflight limits;
  capacity unknown remains fail-closed per ADR-079.

### Phase 5 — Historical, negative, concurrency and compatibility checks

- Q5 bis: report + Story passages cover v5 outcomes, S4 lineage and limits.
- Q8 bis: production validator branch and associated test assertion are
  present as separate technical evidence.
- Independent synthetic case: new symbols/heading and different path/text.
- Q7 negative: `NOT_ESTABLISHED` remains appropriate; never infer causal link
  from date/order or delivery.
- Same file path at revisions A and B is read in parallel with no leakage;
  assert distinct source/revision identity and exact body/range for each.
- Unauthorized/out-of-scope candidate never reaches reader/projection or
  grounding allow-list.
- Existing fixed item, file, character and token ceilings are never exceeded;
  eviction reasons and unused reserve are deterministic.
- v1/v2 serialized projection and stored snapshot fixtures still validate;
  v3 rejects unknown fields and accepts only the new explicit schema.

### Phase 6 — Reconcile, review and report

- Recompute before/after expected proofs actually present in serialized
  requests, selected artifacts, useful/redundant content, request sizes,
  comparable-boundary token estimates, loss reasons and regressions on other
  evidence using identical pinned fixtures/configuration. Distinguish exact
  byte/character counts, local estimates and actual provider usage (which is
  not observed in this provider-free work).
- Review the full diff against every acceptance criterion and ADR boundary.
- Run targeted tests first, then relevant Java/backend and AI Engine tests for
  affected contracts; run `git diff --check`.
- Provide independent review before requesting human acceptance.
- Do not transition the Story to `COMPLETED`, accept it, close the Epic, or
  integrate Git.

## Proposed Test Matrix

| Area | Provider-free validation |
|---|---|
| Q5 bis | Selected report/story locate exact v5 results, S4 lineage and limitations; no path/question branch in production |
| Q8 bis | Selected Java source and test deliver their corresponding branch/assertion, each with its own source/range |
| Generalization | An unrelated source/test/Markdown fixture uses novel identifiers and heading |
| Negative | Q7 preserves scoped `NOT_ESTABLISHED`; passage matching does not manufacture causality |
| Revision identity | Same canonical path in two pinned revisions, concurrent readers, exact body/ranges remain isolated |
| Scope/security | Missing, excluded, unauthorized, traversal and wrong-revision references rejected before read/serialization |
| Allocation | Recoverable 25% target, general-pool borrowing/release, no fill-to-target, preserve important evidence, deterministic justified eviction; existing limits never exceeded |
| Trust/grounding | Core trust tier unchanged; passage reference is present in and only in allowed typed-reference set |
| Contracts | Existing v1/v2 snapshots preserved; strict v3 Java/Python/callback wire compatibility |
| Serialized input | Mock-provider capture contains exact one-copy text and metadata; raw capture not persisted |
| Loss accounting | Available → selected → localized → admitted → projected → serialized; evicted/unavailable/denied; counters correct beyond bounded-detail overflow |
| Measurement | Expected proofs actually serialized, before/after artifact and passage counts, useful/redundant characters, serialized size, estimates, loss reasons and other-evidence regressions |

## Budget and Allocation Details

The initial passage target is 25% of the effective existing repository-context
token ceiling. It is a recoverable allocation target, not a dedicated pool
isolated from general context: unused passage capacity flows to general
context; passages may use available general capacity above the target. No
content is added solely to fill a pool. Selection priority and protected
knowledge/trust floors continue to govern which existing evidence may be
compacted or evicted. Every final output remains within all existing ceilings.
Other extant bounds remain concurrent constraints, not synonyms:

- repository context item/token limits;
- selected source/test content max files, max characters/file and max total
  characters;
- selected Markdown document count, per-document and aggregate character
  limits;
- final projection/prompt preflight and model capacity/output/safety margin.

The implementation must record each applicable limit and local usage.
Token estimates must carry estimator identity and status. Exact serialized
bytes/characters can be measured in tests, but do not by themselves prove
token count or provider safety. ADR-079 preflight remains the authority for
external calls. If the recoverable target cannot pass fixtures under actual
configured limits without sacrificing protected evidence, report the loss;
no ceiling is increased and no optimization campaign is started.

## Risks / Stop Conditions

- Range metadata cannot resolve to exact immutable source text: stop.
- Contract evolution cannot preserve old snapshots or strict-schema
  compatibility: stop.
- Useful passage capacity requires raising any limit: stop and request a
  separate decision.
- Implementation would modify ADR retrieval, weights, S4, scope, trust,
  grounding authorization, provider configuration or Python retrieval: stop.
- The mock boundary would need external provider traffic or raw prompt
  retention: stop and seek a new authorization/design.
- Serialized delivery is mistaken for semantic use/live quality: correct the
  claim and report boundary as `MODEL_USE_UNKNOWN`.

## Future Product-Value Benchmark — Explicitly Out of Scope

The long-term product objective is investigation quality comparable to or
better than a development agent exploring the repository directly, while
reducing rediscovery of knowledge already acquired. The future roadmap may
compare a deep direct-repository investigation with a DevLog-assisted
investigation; the 2026-12-04 architectural investigation is a candidate
reference case. This Story does not build the benchmark, add an evaluation
framework, make live calls or claim comparative product value.
