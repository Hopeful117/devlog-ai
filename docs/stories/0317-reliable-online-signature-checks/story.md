# Story 0317 — Reliable and Explained Online Signature Checks

## Status

**ACCEPTED — 2026-12-28 by the human project owner**, with decisions D1 to D3 as proposed and the limitations listed
below, including that no complete genuine update was tried. Merged in PR #498 the same day. Not released, and not
registered in DevLog.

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

A signature file stored on disk does not always avoid the network. Checked on 2026-12-28 with the published ops-39
archive and its `--bundle`: on a new machine without access to the Sigstore trust servers, `gh` 2.89.0 refused. On the
owner's computer, `gh` 2.106.1 accepted it during a simulated network cut, probably thanks to trust data already stored.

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
- The signatures of a candidate, and those of the Operations chain, are checked in parallel, six at a time. Every one
  must be valid, and the same functions decide. The launcher keeps its own checks from PR #446.
- Retry and reuse apply only inside an installation command. Publication workflows and gates that use the same files
  still make one attempt and reuse nothing. They only gain the explanation.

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
and real durations were checked by a read-only run on the owner's computer.

## Verification record — 2026-12-28

- **Calls for one simulated Development update** (`test_deploy.py`, genuine `update()`, simulated `gh`):

  | Phase | Before | After |
  |---|---|---|
  | Before the confirmation | 25 | 10 |
  | After the confirmation, services running | 30 | 10 |
  | Services stopped | 10 | 0 |
  | **Total** | **65** | **20** |

- **Classes, retries, reuse and messages:** `test_signature_checks.py`. The Python tools and `bootstrap.sh` are compared
  on the same messages. A token placed in the output of `gh` never appears in a message.
- **Chain:** each refused transition refuses the whole chain, in sequence and in parallel.
- **Suites:** `tools/release` and `tools/devlog_mcp` pass. In `tools/standalone`, with a real Docker engine, the 8 tests
  that fail in this environment are the same on `main`. One more, `test_a_failed_validation_login_stops_the_command_at_once`,
  failed once by taking 302 s instead of 30 while the suites ran together. It then passed 30 times out of 30, alone and under
  load, and its module does not load the changed code. The cause was not established.
- **Genuine signatures**, on the owner's computer at `dbb0392b`, `gh` 2.106.1, on a copy of the evidence of the
  retained installation, which was only read. One measurement of each:

  | Check | One attempt, no reuse | Installation command |
  |---|---|---|
  | Active candidate | 16.6 s, 5 calls | 3.9 s, 5 calls |
  | Operations chain | 64.7 s, 29 calls | 21.0 s, 24 calls |
  | Candidate, chain, candidate | 103.4 s, 39 calls | 23.9 s, 29 calls |

  Every genuine signature was accepted. An altered archive, a wrong signer, a wrong source and a damaged bundle were
  refused after one attempt. A simulated network cut was refused after three. The damaged bundle was first explained as
  "unrecognised"; its message was then added to the refusals, and that addition is tested with a simulated `gh` only.
- **Not done:** a complete genuine update or cutover. The number of calls of a cutover (44 before) was not counted.

## Known limitations

- The 60 s limit is counted by process: a tool started by a command receives what is left, but what it uses is not
  given back. In `bootstrap.sh`, an attempt already started is not cut.
- During a cutover, results are reused inside each verification of the source, not from one to the next.

- `gh` gives no distinct exit code for a network failure, so classes come from its messages. A new `gh` version can
  change them; the result is then "unknown", without a retry.
- The correction reaches an installation only with a later Operations version, and the launcher only when its copy is
  replaced. This Story publishes and installs nothing.

## Out of scope

The retained installation, any publication, checking without any network (a fixed trust root would need its own
decision), publication workflows, downloads, and the other Phase 10 obligations. Accepting this Story does not accept
Phase 10.
