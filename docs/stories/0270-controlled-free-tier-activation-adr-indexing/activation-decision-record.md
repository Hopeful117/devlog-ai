# Story 0270 — Activation Decision Record (Phase B gate)

**Status: NOT COMPLETED.** The human project owner completes and signs this
record before any Phase B step. Agents may prepare it, but never fill in
answers, sign it, or infer approval from it.

Facts below come from Google's public pages read on 2026-12-01 (terms
effective 2026-03-23). Check them again on the day of activation; terms and
limits change.

## Q1 — No billing (required: YES to all)

- [ ] The Google project that owns the API key has **no active Cloud Billing
      account** linked. Evidence: date, and console page checked.
- [ ] AI Studio shows the project on the **Free** tier, not Tier 1 or higher.
- [ ] I understand that linking billing in AI Studio upgrades the project to a
      paid tier automatically. Nobody will link billing to this project while
      it is used for DevLog.
- [ ] I accept that DevLog configuration cannot guarantee zero charges (Epic
      invariant 7). Billing absence is a fact I verify, not an application
      guarantee.

## Q2 — Data use on the free tier (required: explicit acceptance)

On unpaid services, Google may use submitted content to improve its products,
and human reviewers may read it. Google asks users not to submit sensitive,
confidential or personal information.

- [ ] I accept that the **ADR chunks** of this repository (`docs/decisions`,
      85 ADRs and 244 chunks at `ddd1745f`) are sent under these terms.
- [ ] I accept that **query text** (questions built by the Story Agent or
      context requests while `RETRIEVAL_ADR_SEMANTIC_ENABLED=true`) is sent
      under these terms.
- [ ] I confirm these documents and queries contain no confidential
      third-party information, personal data or secrets, beyond what the
      content guard (D6) can detect.

## Q3 — Quotas (record values from the project's AI Studio rate-limit view)

| Limit for `gemini-embedding-2` | Value | Checked on |
|---|---|---|
| Requests per minute |  |  |
| Tokens per minute |  |  |
| Requests per day (reset at midnight Pacific) |  |  |

- [ ] The dry-run provider-call count (expected ≤ 244 for a first run) fits the
      daily limit, or the run is accepted to span several days under Story
      0267 suspension.

## Q4 — Regional clause (human interpretation)

The terms say that if API clients are made available to users in the EEA,
Switzerland or the UK, only paid services may be used. The paid-service data
terms are described as applying in those regions.

- My location and intended use (internal, single developer, no third-party
  users): ______
- My conclusion on whether unpaid use is permitted, and which data terms
  apply: ______
- [ ] I accept responsibility for this interpretation. The agent has not
      provided legal advice.

## Q5 — Preconditions

- [ ] Story 0270 Phase A is accepted and merged.
- [ ] Stories 0266/0267 acceptance and the 0266 status divergence are settled,
      or I explicitly accept proceeding without settling them (P7).
- [ ] The operational database is backed up before restart, and I authorize
      migrations V103–V105 on it for this run.

## Authorization

- Run authorized by: ______
- Date: ______
- Scope: a single Phase B run as described in the Implementation Plan §7, for
  source `devlog-ai` only.
