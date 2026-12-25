# Bugfix — A long Operations history stops new Claude connections

## Status

Merged into `main` as `40a9ac48` ([PR 487](https://github.com/Hopeful117/devlog-ai/pull/487)), published as ops-39 and
installed on 2026-12-26, each at the human's request. Formal acceptance of the Story is left to the human.

This corrective Story has no Story number and no DevLog registry entry; allocating one is a human decision. It changes
no decision of [ADR-093](../../decisions/ADR-093.md).

## Problem

After ops-38 was installed, the Claude launcher refused to start on the retained installation, for Claude Code and
Claude Desktop. The application and its data were not affected.

## Cause

At startup the launcher asks the selected manager to verify every Operations transition back to the original
activation. Each installed version adds one transition. The walk stopped at `MAX_DECLARATIONS` (16), the bound of the
lists inside one manifest. ops-38 is the 17th transition, although the whole chain is valid.

The checks made before publication use new installations, which have a short history. They could not see it.

## Correction

- `deploy.py` bounds this walk with its own `MAX_OPERATIONS_TRANSITIONS`, set to 64. Cycle detection and the
  verification of each transition are unchanged. The lists inside a manifest keep their bound of 16.
- `tools/operations/continuity_check.py` rehearses the same check on a private copy of a real installation's history,
  with the tested archive recorded as its next version. It copies no secret and only reads the installation.
- ops-38 is pinned as an authenticated predecessor, so that ops-39 can be built from it.

`continuity_check.py` runs locally, not in CI: CI has no access to the history of a personal installation. Run it
before publishing an Operations version, then with the published bundle before installing it.

## Acceptance criteria

1. A valid history longer than 16 transitions is verified entirely.
2. A cyclic history, or one beyond its own bound, is still refused.
3. Before publication, a version that would stop the launcher on the real history is refused.

## Evidence

- The two new tests of the bound fail with the previous one and pass with the correction.
- On a copy of the retained installation's history, a trial ops-39 is accepted with 18 transitions. The code of ops-38
  under the same conditions is refused, with the error seen by the launcher.
- With the longer bound set in memory only, every later check of the launcher passes on the retained installation.
  The diagnosis stopped before starting the MCP server.
- Two builds of the trial ops-39 give identical bytes. The prepublication gate and the succession check pass from
  ops-38 to ops-39.
- The published ops-39 archive is signed and identical to the one built and checked locally from `40a9ac48`. With its
  real signature, it passes `continuity_check.py` before the installation.
- After the installation, both Claude configurations open a real MCP connection in about 26 seconds, list 38 tools and
  read from DevLog. The five services are healthy, and the recorded data is unchanged except for one more succession
  receipt.

## Known limitations

- Startup verifies every transition, so it slowly takes longer with each version. This is not changed.
- `fresh_cutover.recovery_configuration` uses the same bound of 16 for another walk through the versions. It serves
  only the recovery of a failed initial cutover, and it is not changed.
