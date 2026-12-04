# OpenCode DevLog Preflight Gate

OpenCode-only enforcement for the `explore` delegation handoff. The package
does not depend on or modify the DevLog Companion, Claude integration,
backend, MCP/REST contracts, or Core authorization.

## Compatibility boundary

- The native V2 `subagent` input `{ agent, description, prompt }` was observed
  in the isolated OpenCode V2 2.4.1 probe retained by Story 0248.
- Plugin hook types and lifecycle used here were checked against the official
  `@opencode/plugin@2.4.0` source (OpenCode tag `v2.4.0`,
  commit `44aed4fd144611879046ae923c25541f913780ad`).
- This implementation has not been runtime-tested. The exact SDK loaded by
  OpenCode 2.4.1, Desktop pairing, legacy CLI 1.18.11, and CLI 2.4.0 are not
  certified by this package.
- Context7 documentation lookup was attempted during implementation but its
  service quota was exhausted. Contract checks used the pinned official source
  and repository artifacts instead.

## Behavior

- The Gate observes `execute.before` and `execute.after`; it rejects governed
  `explore` delegation unless the same local session has a matching structured
  handoff bound to a DevLog tool result and the local OpenCode project/workspace.
- Successful DevLog evidence must be a terminal `COMPLETED` execution with
  matching task identity, result, project scope, freshness and accounting.
- A `FAILED_NON_BLOCKING` handoff is allowed only when the Gate observed a
  structurally valid `FAILED` or `NOT_ESTABLISHED` DevLog execution, and the
  handoff explicitly discloses the failure, includes its task ID when present,
  states that context is unavailable/unvalidated, and carries the observed
  failure code. `TIMED_OUT`, pending, transport errors, and malformed outputs
  never authorize.
- A matching handoff may be reused for distinct calls only in the same session
  and project for five minutes from its first terminal observation. Replaying
  a call ID does not dispatch twice or extend the TTL.
- Ambiguous identities on a recognized `task`/`subagent` call fail closed.
  Unrelated tools and valid non-`explore` targets retain their prior behavior.
- Only bounded in-memory metadata is retained. Raw prompts, result bodies,
  credentials and diagnostic messages are not logged or persisted.

## Handoff format

The `explore` prompt must contain exactly one block:

````text
DEVLOG_PREFLIGHT_V1
```json
{
  "schemaVersion": 1,
  "tool": "devlog_devlog_story_agent",
  "projectSlug": "devlog-ai",
  "intent": "the exact intent passed to the DevLog call",
  "status": "COMPLETED",
  "aiTaskId": "UUID",
  "snapshotId": "UUID",
  "contextState": "AVAILABLE",
  "contextDigest": "digest from the result",
  "projectionDigest": "digest from the result",
  "freshness": {
    "status": "PARTIALLY_FRESH",
    "state": "STALE",
    "warnings": ["PROJECT_CONTEXT_STALE"]
  },
  "accounting": {
    "truncated": true,
    "budget": 12000,
    "candidateCount": 100,
    "selectedCount": 25
  },
  "trustTierSummary": ["NOT_EXPOSED_BY_TOOL"],
  "limitations": ["context selection was truncated"]
}
```
````

For the non-blocking failure path, use `status:
"FAILED_NON_BLOCKING"` and `contextState: "UNAVAILABLE_UNVALIDATED"`, preserve
the exact available task/snapshot identity, provide a non-empty `limitations`
array containing the observed failure code, and set
`trustTierSummary: ["UNAVAILABLE_UNVALIDATED"]`. Omit identity properties only
when the observed response had no such identity. Do not synthesize freshness,
scope, or a successful result.

The handoff is not itself proof: the Gate matches it against the DevLog result
captured from the host hook and the same session/project scope.
The current Story Agent response does not expose source trust tiers in its
structured result; use `["NOT_EXPOSED_BY_TOOL"]` rather than inferring tiers
from AI-generated classifications.

## Deterministic checks

No dependencies need to be installed to run the pure gate and installer tests:

```sh
npm test
npm run check
```

The host entry point uses OpenCode V2's plain `{ id, setup }` export shape and
has no runtime npm dependency; the hook behavior was source-checked against the
pinned SDK but has not been exercised inside OpenCode.

## Explicit disposable installation

Do not run these commands as part of unit tests or this Story implementation.
Runtime installation requires separate approval. Both scripts require an
explicit absolute config-root path and refuse to overwrite unowned files:

```sh
node scripts/install.mjs --config-root /tmp/opencode/devlog-preflight-<run-id>/config
node scripts/remove.mjs --config-root /tmp/opencode/devlog-preflight-<run-id>/config
```

Removal verifies the install manifest and the exact package file hashes before
removing anything. It refuses modified files and never deletes an unowned
plugin. Both scripts refuse a statically symlinked config root or destination
path. They are not race-resistant against a hostile local process concurrently
replacing checked directories; run them only in a config root not being
modified by another process.
Never point these commands at the normal user profile without separate
explicit authorization.

### Update and rollback

There is intentionally no in-place overwrite. Keep the exact old package
version (including its remover) and the candidate new version. After separate
authorization, stop all OpenCode processes using this config root; the Gate is
absent during the brief remove/install interval. Run the steps with the same
absolute config root:

```sh
# Update: the old package verifies/removes its own installed hashes.
node "$OLD_GATE/scripts/remove.mjs" --config-root "$CONFIG_ROOT"
node "$NEW_GATE/scripts/install.mjs" --config-root "$CONFIG_ROOT"

# Roll back: the new package verifies/removes its own installed hashes.
node "$NEW_GATE/scripts/remove.mjs" --config-root "$CONFIG_ROOT"
node "$OLD_GATE/scripts/install.mjs" --config-root "$CONFIG_ROOT"
```

If a step fails, stop and inspect the explicit config root; do not delete the
manifest or plugin files by hand. The manifest records the installed package
version and file hashes; use the remover from that exact retained version, then
reinstall the retained version. Deterministic tests exercise this
version-matched update/rollback sequence in temporary directories.
