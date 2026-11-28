# Q1 Experimental Budget Contract v2

## Decision and scope

Q1 budget contract v2 replaces the v1 read-token proxy requirement with a deterministic 64,000-byte ceiling on the canonical serialized B `read_file` result. The previous implementation separately measured UTF-8 content bytes and labeled that value as a token upper bound; v2 does not claim this to be an exact token count. No tokenizer is introduced.

## Exact budget delta

- **v1:** `maxReadBytesPerOperation = 64000` applies to the canonical serialized tool result; `maxReadTokensPerOperation = 8000` separately compared UTF-8 bytes of the content string and was labeled as a token upper-bound proxy.
- **v2:** retain the same `maxReadBytesPerOperation = 64000` serialized-result ceiling and remove the 8,000-token-proxy requirement. Do not reinterpret the v1 proxy or reclassify v1 observations.
- All other limits remain unchanged: 8 model turns, 8 provider calls, 8 tool/action operations, 120 seconds, and 32,768 output tokens per response.
- Core A/C internal limits remain their existing, more restrictive values. The 64,000-byte maximum is not applied to or used to raise those limits.

## Contract identity

- Contract: `devlog-ai-q1-technical-budget-contract-v2.json` (`devlog-ai-q1-technical-budgets-v2`, 2.0.0)
- Contract SHA-256: `466d11674dc6b1c6f17f0fab8062338fe34b1984a6f9e527e6a219f2fc8c43af`
- Manifest: `devlog-ai-abc-first-test-manifest-v2.json` (`devlog-ai-abc-first-test-v2`, 2.0.0)
- Manifest file SHA-256: `b2614276ba4a947084767dc3d267e09f234deb63c97190acff716c6dd0d2522d`
- Manifest canonical SHA-256 (Core identity): `220b0c475f5456607c4a07150b1c8075037f0e822193d9e8218b325f51e733cf`
- B binding: `devlog-ai-q1-b-direct-config-v2.json` (`devlog-ai-q1-b-direct-config-v2`)
- B binding SHA-256: `7f21d5c0742ab3add1a873d7832798d4fd14199574a7aa6e5bfc427261da34b1`
- Source: `0673d1d32433cdaff054d5f1defd1bedd01c0039`; provider/model: `openai_chatgpt / gpt-5.6-luna`. Q1 question, oracle, prompts, source, provider, turn/call/operation/deadline/output limits remain unchanged.

## Measurement boundaries

- `contentUtf8Bytes`: exact UTF-8 bytes in the returned content string; diagnostic only.
- `serializedResultBytes`: exact canonical JSON UTF-8 bytes of the complete result; the existing 64,000-byte ceiling applies here.
- `estimatedTokens`: optional heuristic, clearly marked `ESTIMATED`; never a token measurement.
- provider input/output token metrics: `NOT_MEASURED` unless returned as measured usage by the provider.

## Compatibility and comparability

Historical v1 manifest, V4 config, oracle, RAW answers, Gate 3/4 reports, and statuses remain unchanged. Historical replay must select v1 and its token-proxy semantics. v2 has a distinct manifest/version/digest and is a distinct authorization identity; a v1 authorization does not authorize v2. A/B/C may be compared within v2 under the shared experiment identity, but Gate 5/v2 is not a strict Gate 4/v1 reproduction. Results from these contracts must not be automatically aggregated or historically reclassified.

## Human acceptance and validation record

- On 2026-11-28, the human accepted D1 (this v2 contract), D2 (effective budgets and deadline), D3 (immutable submission snapshot and separate task-owned execution accounting), the provider-free cross-validation, and preservation of historical artifacts. This is local code/contract acceptance only; it does not authorize Gate 5, live execution, provider credentials, or an authorization artifact.
- Accepted Q1 v2 experiment identity: `devlog-ai-abc-q1-budget-v2`; source revision: `0673d1d32433cdaff054d5f1defd1bedd01c0039`; provider/model: `openai_chatgpt / gpt-5.6-luna`.
- Identity digests: manifest file `b2614276ba4a947084767dc3d267e09f234deb63c97190acff716c6dd0d2522d`; manifest canonical `220b0c475f5456607c4a07150b1c8075037f0e822193d9e8218b325f51e733cf`; budget contract `466d11674dc6b1c6f17f0fab8062338fe34b1984a6f9e527e6a219f2fc8c43af`; B binding `7f21d5c0742ab3add1a873d7832798d4fd14199574a7aa6e5bfc427261da34b1`.
- Backend offline Maven: 2,002 tests passed, 0 failures/errors/skips. AI Engine pytest: 1,031 passed. MCP Server offline Maven: 173 tests passed, 0 failures/errors/skips. Total: 3,206 passed.
- Provider-free A/B/C integration simulation: PASS; RAW/derived replay integrity: PASS; replay: READY; external provider/network calls: zero. Semantic quality and comparative eligibility remain `NOT_EVALUATED`.
- The suites and initial simulation ran against an uncommitted worktree based on commit `55d96a1f2202b5dc6670ffee41d61522abc671c8`. The simulation's `runtimeRevision` names that base commit; it does **not** mean the execution used a clean checkout of that commit. The source/test content fingerprint for the 40 changed Python/Java source and test files was `ab2e094e6df370aa61a4191889d42a8878acd15e5e0cde621b201d2df05016bb`. The original simulation recorded harness fingerprint `c837ad886d57b3401c4829149ede3207974ec43e12c4570bb21f252eb27bf60d`. This decision file is itself listed in the harness identity inputs; therefore, the acceptance-record edit requires a new provider-free simulation provenance record. It does not change executable source or invalidate the three completed code suites.
- Accepted reservations remain: `remoteCancellation: UNCONFIRMED`; no real provider measurements; no semantic evaluation; no deployed MCP/Core connectivity validation; and no strict cross-version reproduction claim. Historical v1 artifacts, oracle, prompts, and Gate 3/4 reports remain unchanged. Stories 0232 and 0237 are not globally accepted; the Agent Response Reliability Epic remains open.
