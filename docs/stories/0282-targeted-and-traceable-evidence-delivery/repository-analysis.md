# Story 0282 — Repository Analysis

## Status

**OWNER ACCEPTED — design decisions D1–D9 incorporated; provider-free implementation authorized after canonical registration/start read-back.**

## Reference State and Context Sources

- Requested design base: `origin/main` =
  `21831e07fa51f830765dc3736ebaa17e59342ba7`.
- The original worktree was detached at `7ecc16806e3dea3c412f98139952ed0cfabb6f54`
  and had 39 pre-existing modified/untracked paths. They were not changed.
  Existing worktrees were preserved. Inspection and artifact preparation used
  a separate clean detached worktree at the requested SHA.
- `git ls-remote origin refs/heads/main` returned the requested SHA. In the
  isolated worktree `HEAD`, `origin/main` and `origin/HEAD` resolve to that
  same commit; the worktree remains detached and clean except for this draft.
- Before repository inspection, the required DevLog Story Agent preflight was
  run at the explicit SHA with stable idempotency key
  `devlog-evidence-delivery-design-preflight-21831e07-20261204`. It completed
  after resuming the exact same request. Task/snapshot:
  `0b43f63c-0596-40a0-96fc-f5631880fc69`; context digest
  `569adda0815d409fa2ac67dfe77ee27249099105d2f93e998be3378951e1118e`.
  The provider call was separately authorized by the owner before execution.
- DevLog resolved and pinned the requested revision consistently, but the
  context was **STALE/PARTIALLY_FRESH**, low-confidence and truncated at
  11,946/12,000 tokens (60 selected of 1,271 candidates). Content and symbol
  enrichment were truncated/skipped; baseline analysis remained at
  `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`. The returned AI analysis is
  untrusted interpretation, not a design decision. Repository artifacts and
  implementation below are the authority for current physical state.
- No additional provider call, campaign, code test, index/ingestion operation,
  runtime change or Story/Epic lifecycle transition was performed.

## Story Number and Canonical Status Reconciliation

- Repository Story directories end at `0281-mcp-runtime-recovery`; no
  `0282-*` directory exists at the design SHA. DevLog
  `resolve_engineering_story(projectSlug=devlog-ai, storyNumber=282)` returned
  “Story 282 not found”. **0282 is therefore the next available sequential
  repository number as of this base**, not a registered DevLog Story. No
  registry entry/UUID has been created.
- DevLog status reads: 0279 `REGISTERED`; 0280 `IN_PROGRESS`; 0281
  `COMPLETED`, with registry target commit
  `8e1f1502c5ac1861b1413152d0bd649dd8f1a7db`.
- Repository Story 0279 contains prior accepted implementation/evaluation
  material although registry status remains `REGISTERED`; this is a
  documentation/registry mismatch to reconcile through the human lifecycle,
  not to repair in this design task.
- Story 0280's source and implementation plan preserve campaign verdict
  `INCONCLUSIVE`, with human acceptance pending. It is an evaluation, not
  functional acceptance. No transition or verdict change is proposed.
- Story 0281's checked-in story says delivery is merged but the DevLog closure
  was not rechecked; the current registry says `COMPLETED`. Reconcile the
  delivery/closure wording with an authorized read-back before treating that
  documentation as current. This is not a dependency that blocks 0282 design.
- Relevant roadmap entries also need lifecycle reconciliation: 0260, 0279,
  0257–0259 and the listed earlier dependencies are `REGISTERED` in DevLog;
  0264 and 0265 are `IN_PROGRESS`; 0262 and 0263 are `COMPLETED`. In particular,
  Epic text describes 0260 as a bounded discovery increment and references
  locally accepted work 0257–0259, while their registry states remain
  `REGISTERED`. Keep the documentation and registry discrepancy visible; do
  not synchronize or transition them in this task.
- The Epic file states that the Epic remains open and that individual Story
  gates govern work. No separate Epic registry status was queried. No status
  transition is proposed.

## Governing Architecture — Repository Evidence

### ADR-063

Accepted ADR-063 separates retrieval, consumer composition, projection,
grounding and expansion. Composition owns bounded selection and budgets;
projection represents that subset in the consumer contract. Canonical
references carry source/revision, provenance, trust and citability; trust is
not inferred from similarity. This Story is consistent only if passage
selection refines an already selected Core context and preserves the exact
reference semantics. It must not be a new retrieval channel or make all
visible text citable by default.

### ADR-067

ADR-067 keeps deterministic scope/context construction, references, trust,
grounding and validation in Java Core, and probabilistic interpretation in the
AI Engine. Python cannot access the repository, reconstruct context, broaden
the grounding set or promote AI output to trusted knowledge. The proposed
deterministic passage choice belongs in Core; its output remains evidence, not
an answer or a semantic validation.

### ADR-069

ADR-069 makes one immutable Core context the authority and treats the
Story Context Agent projection as a versioned, non-broadening view. It requires
separate context/projection identity, exact source revisions, typed
references, trust/provenance, accounting and a grounding mapping. The current
projection emits `story-context-agent-projection/v1` / `sca/v1` or v2 / sca/v2
for question-aware requests. Its `extra="forbid"` Python model is strict.
Adding passage ranges/outcomes to the serialized projection therefore requires
an explicit new version and coordinated Java/Python/callback handling, unless
the chosen implementation proves all needed metadata already exists in the
existing wire shape. Existing projection snapshots cannot be reinterpreted.

### ADR-079

ADR-079 distinguishes selection, projection/prompt, provider output, model
capacity and safety margin. Projection reduction must remain Core-owned and
must not trigger a second retrieval or allow Python to recover omitted
context. No context or output ceiling may be raised here. Before any future
provider call, the existing fail-closed budget preflight remains authoritative.
This Story may add deterministic size measurements and estimates; it cannot
claim a new estimate is a safe bound or a live quality result.

**No architectural contradiction is established** if the Story remains a
Core-side refinement of selected content, preserves non-broadening/typed
grounding rules, explicitly versions any changed wire shape, and holds all
budgets fixed. If implementation requires a new retrieval authority, Python
repository access, a broadened allow-list or higher budget, stop and request a
separate human/ADR decision. No new ADR is currently required by the proposed
design.

## Current Pipeline and Reusable Components

The inspected path is:

1. `RepositoryContextEngine` builds a `ContextRequest`, collects existing
   candidates, ranks and selects evidence, enriches selected Java symbols and
   file content, composes a `RepositoryContext`, then captures the result.
2. `BudgetedDiverseEvidenceSelector` admits requested files and relevant
   categories under current item/token ceilings, recording selection reasons.
   It has no question-specific oracle logic.
3. `SelectedContentAllocationPolicy` orders selected file-content allocations
   from intent/guidance terms, file priority, symbols, layer and relevance.
   The current term extraction does not include `ContextRequest.question`.
   That is an existing extension seam for question-driven allocation, not
   permission to modify retrieval ranking.
4. `SelectedFileContentEnricher` reads eligible selected files through
   `SecureRepositoryContentReader` from a workspace synchronized to each
   evidence's `resolvedRevision`, then currently retains a bounded prefix.
   Its workspace cache key includes source ID and revision. It presently
   covers source/test/config files; Markdown document bodies are collected
   separately.
5. `DocumentBodyCollector` already reads at a pinned `RepositoryRevisionScope`,
   enforces document count/per-document/aggregate character ceilings and uses
   `AdrExcerptBuilder` for selected semantic ADR chunks. General document
   bodies may be truncated prefixes. This existing ADR-specific mechanism and
   all admission/ranking/S4 settings must remain unchanged.
6. `EngineeringContextContractMapper` deterministically maps evidence,
   content, trust tier, provenance and scope into the public Engineering
   Context contract; technical items are scope-filtered.
7. `StoryContextAgentProjectionV1` constructs the Core-owned versioned
   projection, calculates its digest, carries the pinned repository evidence
   snapshot and exact allowed typed grounding references, and validates source
   revision consistency.
8. `ContextLossLedger` already accounts for candidate/selection/projection/
   grounding and several content loss reasons with bounded details and
   counters. It does not currently prove that passage text reached the provider
   or was used by the model.
9. `AiInteractionTraceRequest`/`InteractionTrace` carry request fingerprints,
   prompt fingerprint and execution/provider status metadata, but also have
   optional raw prompt/response fields. The Story must not persist new raw
   passage or prompt content there. Existing digest/fingerprint and status
   fields can support correlation.
10. `PromptRequest` carries context, selection and projection digests. The
    AI Engine's strict projection schema accepts only explicit v1/v2 contract
    versions.

## Accepted Design and Decisions Applied

### Keep the existing candidate universe

Treat the already selected and authorized evidence list as the maximum
eligible set. Passage discovery reads only an eligible artifact at the already
resolved `(sourceId, revision)` using secure path validation. It cannot
introduce a new candidate or use request text to escape file/story scope.

### Alternatives considered

| Option | Assessment |
|---|---|
| Keep generic prefixes and rely on a later agent file read | Rejected as the only behavior: it repeats the observed handoff loss and weakens the value proposition, although direct repository inspection remains a valid verification path. |
| Send complete files or raise context/content budgets | Rejected: conflicts with the explicit no-budget-increase constraint and ADR-079's measured/fail-closed budget policy. |
| Let Python search or slice repository files | Rejected: violates Java/Core authority, immutable revision/scope and ADR-067/069; introduces a second selection authority. |
| Add a new retrieval service, index or semantic search stage | Rejected: outside scope, duplicates existing selection and conflicts with the decision to suspend generic ADR retrieval optimization. |
| Extend current selected-content allocation and pinned reader | Recommended: the code already has bounded selected-file enrichment, a query-aware allocator, a secure revision-pinned reader, document limits, typed authorization and a versioned projection. The current seams need exact-range and loss-state support but do not require a second retrieval system. |

### Locate deterministic passage windows

Extend the existing selected-content allocation path, rather than adding a
retrieval service. Use:

- the user question and existing intent/guidance terms;
- already extracted symbol/declaration names for source and test files;
- Markdown headings/title lines and the neighboring paragraph/list/code block;
- bounded content-term matching against the full file already read at the
  pinned revision.

Prefer exact phrase/symbol matches, then distinctive term coverage and current
evidence allocation/rank. Preserve a whole interpretive unit (conditional
branch/assertion/method or coherent document section); do not shorten a passage
at the cost of ambiguity. Merge overlapping windows, use stable
line/reference tie-breaks, and retain necessary neighboring context. No model
or embedding call is part of passage selection. No oracle path or
Q5/Q8-specific rule is permitted.

### Allocate within the existing ceiling

The owner accepts an initial target of **25% of the effective existing context
budget**, as a recoverable allocation rather than a fixed partition. Unused
passage capacity is available to general context; useful passage allocation
may exceed its initial target when general capacity remains. The final
composition remains subject to all existing item, token, character,
projection and provider-preflight limits. It must not add irrelevant content
to fill the target or systematically displace important existing evidence.
Any eviction is deterministic, justified and accounted. The 25% is a starting
design hypothesis, not a demonstrated optimum; optimizing the percentage is
out of scope.

Use current selection/protection semantics (including trust/knowledge floors
and existing rank/priority) to identify important existing evidence. Do not
invent a new trust ranking by inference. Where passage allocation conflicts
with protected or mandatory evidence, the passage yields unless the owner
approves a different policy.

### Represent each passage once and trace it

Use the evidence item's existing `content.text` as the sole serialized text
representation, containing the chosen passage text (or bounded joined
passages). Add range metadata without copying passage text, at minimum:
source revision, canonical path, 1-based inclusive `startLine`/`endLine`,
passage/artifact kind and bounded selection reason. Keep the existing evidence
reference, provenance, extraction metadata and Core-assigned trust tier.
Precisely define offsets and newline normalization before implementation;
line ranges must resolve against the exact UTF-8 bytes/text read at that
revision.

Validate that every rendered range is a subset of the existing evidence item,
that the item is in the canonical projection and allowed grounding set, and
that content/range/reference/trust revisions agree. Never derive new
authorization from passage matching.

The bounded state path distinguishes evidence available, selected artifact,
passage localized, passage admitted, passage evicted, passage projected and
passage present in the serialized request. Unavailable and scope/authorization
rejections carry explicit reasons. Selection/localization/admission/projection
are not evidence of serialization; serialization is not proof of external
provider receipt or model use. Reuse ContextLossLedger and existing trace
fingerprints where possible; do not persist raw prompts or sensitive payloads.

### Version and retain historical contracts

First verify end-to-end whether existing content, provenance and metadata
contracts can represent one or more exact ranges, semantic units and passage
outcomes unambiguously, without duplicate text or undocumented conventions.
Current `RepositoryEvidenceContent` has text/status/reason/policy/revision but
no exact line range; public `EngineeringEvidenceContent` exposes
status/text/reason/revision; `StoryContextAgentProjectionV1` carries evidence
as a map and Python uses a strict outer v1/v2 version contract. The nested
context map is permissive, but that alone does not establish a typed,
versioned range contract. Prefer an existing typed contract if the bounded
spike proves it is sufficient. If it is not, the owner authorizes an explicit
`story-context-agent-projection/v3` / `sca/v3` evolution, coordinated across
Core, Python strict schema, prompt and callback checks. Preserve v1/v2
snapshots as immutable and readable. Any additive public REST range field
needs compatibility tests. Do not reinterpret existing fields/snapshots or
redesign the wider SCA.

`ContextLossLedger` may need an additive version for passage outcomes; retain
a v1 reader for persisted historical snapshots and test bounded overflow.
Prefer its existing counts/reason/accounting structure over a second ledger.
Keep `InteractionTrace` at metadata/fingerprint level; use an in-memory
provider-free mock capture to prove serialization, not persisted raw prompt
fields.

## Tests and Measurements Required

Provider-free tests must include:

- Q5 bis report/story passage text with v5 results, S4 lineage and limitations;
- Q8 bis validator branch plus matching test assertion;
- an independent source/test/Markdown scenario with new symbols and terms;
- Q7 as a negative control preserving `NOT_ESTABLISHED`;
- same canonical path at revisions A/B, read concurrently and isolated;
- out-of-scope and unauthorized references rejected before content access;
- passage ranges, exact UTF-8 text, pinned revision and digest consistency;
- existing per-file, aggregate-character and repository token ceilings;
- reserve behavior, passage priority, lower-value eviction and unused reserve;
- trust tiers and typed references unchanged and mutually consistent;
- old v1/v2 snapshot/schema compatibility and v3 strict-schema rejection/
  acceptance;
- capture of the exact serialized input at a mock provider call boundary,
  with no external provider and no persisted raw capture.

At identical fixture revision and configuration, report before/after:

1. candidate/selected artifact counts;
2. target passages identified and actually rendered;
3. useful passage characters and duplicate/redundant representation;
4. serialized request bytes/characters;
5. token estimate, estimator identity and exact/estimated status;
6. selection, enrichment, projection, budget-eviction, unauthorized and
   unavailable reasons.

Do not count test capture as a provider invocation. Do not claim semantic
quality, live model usage, actual provider consumption or cost savings from
provider-free measurements. The long-term direct-repository versus
DevLog-assisted investigation benchmark is a future roadmap item, not this
Story.

## Risks and Stops

1. **Range ambiguity/normalization:** CRLF, Unicode and repeated lines can
   invalidate apparent offsets. Use line ranges defined over the exact pinned
   decoded text and test UTF-8/line endings. Stop if exact ranges cannot be
   tied to the serialized text.
2. **Multiple budget owners:** file enrichment, document-body admission,
   repository context and final prompt have different limits. Do not treat
   one cap as a substitute for another or raise any cap. Measure each layer.
3. **ADR retrieval coupling:** altering ADR candidate retrieval, order, S4,
   semantic admission or chunk hit policy is explicitly out of scope. Use only
   already selected evidence and keep current ADR excerpt behavior unless a
   separately approved scope change is required.
4. **Wire compatibility:** v1/v2 projection, strict Python schema, callbacks
   and historical snapshots must remain compatible. Any inability to read
   historical snapshots blocks the change.
5. **Authorization leakage:** visible passage text must not create a
   citable reference. Reference not in scope/allow-list is rejected before
   reading or serialization.
6. **False confidence:** serialized passage presence proves delivery to the
   mock call boundary only, not model attention or use. Report that boundary
   explicitly.
7. **Budget reserve inadequate:** if the recoverable target cannot deliver
   evidence under unchanged ceilings without displacing protected evidence,
   report the bounded loss; do not increase budgets or launch a percentage
   optimization campaign.
8. **Architecture drift:** new retrieval/index, Python repository access,
   broader corpus, trust change, or live validation requires a separate
   human decision and potentially an ADR.

## Conclusion

Repository evidence supports a bounded change to selected-content allocation
and projection: the currently selected file content reader returns a prefix,
the document collector has a separate prefix path except for its existing
ADR-specific excerpts, and exact ranges are not carried in the existing
content contract. Reuse the pinned reader, evidence identity, allocation,
projection and ledger; add explicit versioned range metadata only where the
current contract cannot express it. The strongest compatibility constraint is
ADR-069's versioned projection and immutable historical snapshot contract.

The 25% initial target and recoverable allocation semantics are accepted by
the owner, but remain a design hypothesis rather than an empirically optimized
value or a change to configured budgets. The exact range wire representation
must be checked against existing contracts before introducing a versioned
change. The owner authorizes v3 only if that check demonstrates it is needed.
No ADR amendment is indicated if the boundaries above are retained.
