# Story 0317 — Reliable and Explained Online Signature Checks

## Status

**DRAFT — 2026-12-28.** Design proposed. Implementation is not authorized until the human project owner approves it.

- **Origin:** Phase 10 obligation deferred by D3 on 2026-12-24 ([roadmap](../../roadmap.md)): "online signature
  failures are neither retried nor explained, and validation is slow". Also a limit recorded at the
  [closure of HD-IL-13](../HD-IL-13-ADDITIVE-OWNERSHIP/story.md).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. No DevLog tool is available in this session. Every statement below
  comes from the repository at `a85e936`, or from a check named here.

## Objective

A passing network failure no longer blocks an installation command. When a signature check does refuse, the operator
is told why. The same signature is no longer checked many times by one command. **No refusal becomes an acceptance.**

## Problem

Signatures are checked by running `gh attestation verify`, about 2.4 s each on the retained installation (34 calls
in 80 s, measured on 2026-12-24).

### Failures are not retried

`deploy.py`, `development_candidate.py`, `release.py` and `bootstrap.sh` each run the command once. One failure
refuses the whole operation. On 2026-12-23 a transition stopped this way before any service was stopped. A passing
failure among its 44 checks was the most probable cause, but it could not be proven, because the cause was hidden.

A signature file stored on disk does not avoid the network. Checked on 2026-12-28 with `gh` 2.89.0 and the published
ops-39 archive with its `--bundle`: without access to the Sigstore trust servers, `gh` refuses.

### Failures are not explained

| Place | What is lost |
|---|---|
| `verify_operations_provenance`, `verify_attestation` | `gh` exits with 1 for a network failure. Its message is dropped, and the operator reads "verification failed", as for a forged file. Reproduced with ops-39. |
| Callers in `deploy.py` | They replace the error with a general one, such as "candidate evidence is unavailable". |
| `failure_diagnostic` in `fresh_cutover.py` | It prints `DeploymentBlocked (raw details withheld)`. Reproduced. |
| `classify_subject` in `release.py` | A network failure during the check is reported as "attestations do not verify". |
| Desktop launcher | One fixed sentence for every cause. |

### The same signatures are checked again and again

Checking a Development candidate takes 5 signatures. Read from the code, one Development-to-Development update checks
candidates 13 times:

| Moment | Candidate checks | Calls |
|---|---|---|
| Before the confirmation | 5 | 25 |
| After the confirmation, services running | 6 | 30 |
| Services stopped | 2 | 10 |
| **Total** | **13** | **65, for 10 distinct signatures** |

At 2.4 s each, that is about 2 min 35 s, including about 24 s of downtime. This is an estimate, not a measurement.
The Operations chain adds one signature for each installed version.

The Desktop launcher was already corrected in PR #446: 85 s became about 16 s, by checking in parallel and reusing
results. The installation commands did not receive that correction.

## Design

### One shared way to run a signature check

The Python tools use one function, placed in `development_candidate.py`, which already ships in Operations. The
signed file lists do not change. The `gh` arguments, the 180 s limit and all checks on the result stay as they are.

### Retry only recognised passing failures

| Class | Examples | Retried |
|---|---|---|
| Passing | timeout, connection cut, DNS, HTTP 5xx, trust servers unreachable | yes |
| Rate limit | GitHub quota reached | no, explained |
| Local setup | `gh` missing, not signed in | no, explained |
| Refused | signature, signer, source or subject does not match; no signature found | **never** |
| Unknown | any other message | **never**, reported as unknown |

At most 3 attempts, after about 2 s then 5 s. One command spends at most 60 s on retries in total, so a real outage
still ends quickly. A retry runs the identical, complete check. After the last attempt, the command refuses.

A wrong classification can cost time or give a wrong explanation. It can never accept a signature, because only a
successful `gh` check followed by the existing checks accepts.

### Explain without leaking

The message names the subject, the class, the number of attempts and what to do. It never contains the raw output of
`gh`, its arguments or a token. The cause passes through the general errors above and reaches the terminal, the
operation journal and the launcher's error output. `release.py` reports unavailability as unavailability.

### Check each signature once per phase

- Within one command, a **successful** check is reused for the same arguments on byte-identical files, as the launcher
  does today. A failure is never reused, and nothing is written to disk.
- **Everything is forgotten after the operator confirms**, once the lock is held. The checks after the confirmation
  are therefore genuine, as today.
- Distinct signatures are checked in parallel, six at a time. The existing sequential checks still decide.

Expected for the update above: 20 genuine checks instead of 65, and none while services are stopped.

## Decisions for the owner

1. **D1 — Retry policy.** *Proposed:* 3 attempts, 60 s in total for one command, recognised passing failures only.
2. **D2 — Reuse within one command.** *Proposed:* yes, and forgotten at the confirmation. A signature withdrawn during
   the few minutes between two checks of the same phase would be noticed by the next command, not the current one.
3. **D3 — Scope.** *Proposed:* installation commands, `bootstrap.sh` (retry and explanation only) and the Desktop
   launcher. Publication workflows and their gates do not change.

## Acceptance criteria

- **AC-1** A passing failure followed by a success lets the command continue, with the same result as without failure.
- **AC-2** An invalid signature, wrong signer, wrong source, wrong subject, altered file or missing signature is
  refused after exactly one attempt.
- **AC-3** A lasting outage ends in a refusal within the retry limit, and changes nothing that a refusal does not
  change today.
- **AC-4** Each class gives its own message in `deploy.py`, the cutover journal, `release.py`, `bootstrap.sh` and the
  launcher. No message contains `gh` output, arguments or a token.
- **AC-5** A simulated Development update runs each distinct signature once per phase, and none while services are
  stopped. The number of calls before and after is reported.
- **AC-6** A changed file, changed arguments or an earlier failure is never answered from memory. After the
  confirmation, every signature is checked again.
- **AC-7** The `gh` arguments are identical to those of today.
- **AC-8** Existing `tools/standalone`, `tools/release` and `tools/devlog_mcp` suites pass.

Tests use a simulated `gh`. The implementation environment cannot reach the Sigstore servers, so genuine signatures
and real durations need a read-only run on the owner's computer. The report will say whether it was done.

## Known limitations

- `gh` gives no distinct exit code for a network failure, so classes come from its messages. A new `gh` version can
  change them; the result is then "unknown", without a retry.
- The correction reaches an installation only with a later Operations version, and the launcher only when its copy is
  replaced. This Story publishes and installs nothing.

## Out of scope

The retained installation, any publication, checking without any network (a fixed trust root would need its own
decision), publication workflows, downloads, and the other Phase 10 obligations. Accepting this Story does not accept
Phase 10.
