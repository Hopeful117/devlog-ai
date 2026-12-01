# Story 0270 — Activation Decision Record (Phase B gate)

**Status: COMPLETED AND SIGNED on 2026-12-01 by the human project owner.**

The owner gave the answers below explicitly in the Claude Code session on
2026-12-01, through structured questions. The agent transcribed them without
adding or inferring any answer. **Signing this record does not authorize the
Phase B run.** The Authorization section stays empty until the owner gives a
separate, explicit go for one run.

Facts below come from Google's public pages read on 2026-12-01 (terms
effective 2026-03-23). Check them again on the day of activation; terms and
limits change.

## Q1 — No billing (required: YES to all)

Owner's answer: **"Verified: no billing, Free"** (checked on 2026-12-01).

- [x] The Google project that owns the API key has **no active Cloud Billing
      account** linked. Verified by the owner in the Google console on
      2026-12-01.
- [x] AI Studio shows the project on the **Free** tier, not Tier 1 or higher.
- [x] I understand that linking billing in AI Studio upgrades the project to a
      paid tier automatically. Nobody will link billing to this project while
      it is used for DevLog.
- [x] I accept that DevLog configuration cannot guarantee zero charges (Epic
      invariant 7). Billing absence is a fact I verify, not an application
      guarantee.

## Q2 — Data use on the free tier (required: explicit acceptance)

On unpaid services, Google may use submitted content to improve its products,
and human reviewers may read it. Google asks users not to submit sensitive,
confidential or personal information.

Owner's answer: **"Accept ADRs and queries"**.

- [x] I accept that the **ADR chunks** of this repository (`docs/decisions`,
      85 ADRs and 244 chunks at `ddd1745f`) are sent under these terms.
- [x] I accept that **query text** (questions built by the Story Agent or
      context requests while `RETRIEVAL_ADR_SEMANTIC_ENABLED=true`) is sent
      under these terms.
- [x] I confirm these documents and queries contain no confidential
      third-party information, personal data or secrets, beyond what the
      content guard (D6) can detect.

## Q3 — Quotas (from the project's AI Studio rate-limit view)

Owner's answer: **"Not shown; allow multi-day"**.

| Limit for `gemini-embedding-2` | Value | Checked on |
|---|---|---|
| Requests per minute | not shown in AI Studio | 2026-12-01 |
| Tokens per minute | not shown in AI Studio | 2026-12-01 |
| Requests per day (reset at midnight Pacific) | not shown in AI Studio | 2026-12-01 |

- [x] The limits are not known in advance. The owner accepts that the first
      run (about 244 provider calls) may span several days under the Story
      0267 quota suspension. The Phase B plan treats any suspension as normal
      waiting, never as a reason to force-resume repeatedly.

## Q4 — Regional clause (human interpretation)

The terms say that if API clients are made available to users in the EEA,
Switzerland or the UK, only paid services may be used. The paid-service data
terms are described as applying in those regions.

Owner's answer: **"Internal use, unpaid OK"**.

- Intended use: a single developer and an internal tool; no API client is
  offered to third-party users.
- Conclusion: the owner concludes that unpaid use is permitted for this
  internal use.
- [x] I accept responsibility for this interpretation. The agent has not
      provided legal advice.

## Q5 — Preconditions

- [x] Story 0270 Phase A is accepted and merged (PR #260, `0a041de0`).
- [x] Stories 0266/0267 acceptance and the 0266 status divergence are settled:
      both were accepted on 2026-12-01, and DevLog shows both `COMPLETED`.
- [x] Owner's answer **"Yes, after backup"**: the operational database is
      backed up with a verified `pg_dump` before any change. I authorize, as
      part of the single Phase B run, migrations V103–V105 and the
      `REINDEX DATABASE` plus `REFRESH COLLATION VERSION` maintenance (B4).

## Signature

- Signed by: the human project owner (signature given in the session on
  2026-12-01: "I sign the record")
- Date: 2026-12-01

## Authorization (Phase B run) — GIVEN

- Run authorized by: the human project owner, in the session on 2026-12-01
  ("Yes, authorize the run"), after the key placeholder was filled in and
  checked (present, well-formed, never displayed)
- Date: 2026-12-01
- Scope: a single Phase B run as described in the
  [Phase B Execution Plan](phase-b-execution-plan.md), for source `devlog-ai`
  only. It must explicitly include the history sync (B6) and the redeploy
  limited to `backend` and `ai-engine` (B7).
