# Story 0286 — Independent provider-free oracles

The following expectations were set before production changes. Length is the final serialized Java string length, not an estimate or a UTF-8 byte limit. Evidence identity is its canonical reference, irrespective of how many representations contain it.

| Fixture | Independent expectation |
|---|---|
| Strict transport against old Core | Strict-only route attempted; legacy route counter remains 0 (its handler would call an embedding port). Structured error for 404, server unavailable, redirect, missing or inconsistent attestation; no retries on legacy route. |
| Core with channels on/off, question present/absent, provider available/unavailable | Generation, embedding, analysis submission, investigation and ingestion/indexing counts all 0. No implicit escalation. Question still reaches deterministic discovery. Undeclared collector invocation count stays 0; omission is visible. |
| Pinned checkout available, different from knowledge baseline | Exact requested/resolved repository SHA returned; old baseline and its separate freshness/coverage remain visible. Missing or incompatible local revision fails closed, without a fetch or ingestion. |
| Normal delivery with one cited proof appearing in both representations | Returned count 1. Scope, trust, excerpt and its qualifications unchanged. JSON length ≤ 25,000. |
| First proof with a necessary passage or qualification > 25,000, followed by short proof B and short proof C | Deliver B, C in order, omit first reference, keep Core digest and selected count; no excerpt clipping and no artificial pointer-only evidence. |
| Oversized optional project notes; short proofs with escaping and Unicode | Drop optional metadata before dropping proofs; valid JSON with useful evidence and explicit omissions; exact final bound. |
| All selected proofs individually too large or contain no useful material | Distinguish from no selected proofs. Count all omitted identities, report why none are useful; return success with insufficiency if the mandatory envelope fits. |
| Mandatory metadata cannot fit | Small structured error, not a cut JSON string. |
| MCP → HTTP → Core → selection → projection | Use an existing local checkout and deterministic evidence, both semantic channels on, question present. Require all five boundary counts to be zero and at least one usable proof inside the limit. |
| Historical calls and replays | Existing defaults and historical results/oracles remain unchanged, including the Story 0282 limit and ADR-087 semantics. |
