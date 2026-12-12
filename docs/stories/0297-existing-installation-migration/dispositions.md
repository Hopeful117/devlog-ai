# Story 0297 — Human disposition records

Status: **D-CONFIG and D-KEYCLOAK ACCEPTED by the operator (2026-12-12, see each record).** Any other record below is still pending. These
records list key names, counts and identities only; no setting or secret value
appears. Acceptance is recorded only from the operator's explicit statement.
Under AC04 and AC05 each disposition still needs that approval, and
operational preservation is claimed only after the authorized migration has
run.

## D-CONFIG — 53 configuration settings excluded with target defaults

| Binding | Value |
|---|---|
| Source configuration fingerprint | `827e4571437b3149230447ff63746881a34eeaf767e8d4515d0b516707a98522` (restored by retained adoption of the legacy capture, Phase 10 fix; reproduced exactly from live Docker evidence. The rebinding to `de24dfd1…` of PR #322 is superseded and must not be used.) |
| Disposition file (private, outside Git) | `~/.config/devlog-ai/historical-migration/dispositions-827e4571437b3149.json`, SHA-256 `23cb496f…` (the original file; binds `827e4571…`). The file bound to `de24dfd1…` is superseded and must not be used. 53 keys (backend 32, ai-engine 21), all `EXCLUDE_TARGET_DEFAULT`. Same key set and dispositions as the earlier file (SHA-256 `23cb496f…`, fingerprint `827e4571…`). |
| Effective target contract (Git blobs at `main` `53606799`) | `tools/standalone/compose.yaml` `0f15e6fe`; `backend/src/main/resources/application.properties` `d389582c`; `ai-engine/app/core/config.py` `a4ba586c`; `ai-engine/app/core/logging.py` `f2f9b3dd`; `ai-engine/app/services/interaction_trace.py` `0ad7cf15` |
| Evidence | Read-only live classification, 2026-12-09: `CONFIGURATION_RECONCILED`, no blocking key, no stale disposition. 36 further settings are mapped exactly. Values were compared in memory only. |

**Equivalence.** All 53 settings are equal in effect to the target:

- **46** equal the effective target default, from `application.properties`
  or the AI Engine source.
- **7** fall outside the target Compose contract, and their values still
  equal the target defaults. Their consumers are:
  - Spring Boot 4.1.0 legacy relaxed binding, verified with the real
    `spring-boot-4.1.0.jar`: dashes in a property name may also map to
    underscores. This applies to `DEVLOG_EVALUATION_LIVE_BOOTSTRAP_ENABLED`
    (gates the evaluation-only task-binding endpoint),
    `DEVLOG_REPOSITORY_OBSERVATION_ENABLED` (outranks
    `REPOSITORY_OBSERVATION_ENABLED`; both are `false` at the source) and
    `LOGGING_LEVEL_ORG_SPRINGFRAMEWORK_TRANSACTION`.
  - The AI Engine: `AI_TRACE_LEVEL` and `LOG_LEVEL`.
  - The JVM: `JAVA_TOOL_OPTIONS`. Its four `-D` system properties outrank
    environment variables in Spring, and all four equal the target defaults.
  - `DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET`: no Core property consumes it. It
    equals the exactly mapped service-auth secret, which the MCP signer uses
    as its fallback. This MCP confirmation-signing configuration remains
    subject to AC08–AC10.
- No disposition changes behaviour or weakens security.

**Revalidation.** This record becomes invalid, and the classification must be
re-run, if any of these changes:

- the source fingerprint;
- the disposition file digest;
- a target-contract blob listed above;
- the selected release's `compose.yaml`.

**Rebinding (2026-12-09).** The source fingerprint changed because the
historical Compose inputs of `ai-engine`, `backend` and `frontend` were
under `/tmp/opencode/…`, which no longer exists after a host restart. A
byte-identical `docker-compose.yml` exists only under a temporary OpenCode
worktree, and the frontend images file is missing. Read-only comparison
of the two inventories (before and after): service settings, environment
key names, mounts, ports and identities are identical; only the compose
input references and the fingerprint differ. The rebinding changes no
disposition. It is not an acceptance, and the source's Compose
definitions can no longer be verified byte for byte.

**Operator acceptance: ACCEPTED** (recorded 2026-12-12 from the operator's explicit statement in the Story 0297 session).
Bindings: source fingerprint `827e4571437b3149230447ff63746881a34eeaf767e8d4515d0b516707a98522`; disposition file SHA-256 `23cb496f…`; 53 keys (backend 32, ai-engine 21), all `EXCLUDE_TARGET_DEFAULT`; reviewed revision of this document SHA-256 `3ca9b26d8b4af57d11d3b398479d156551e6f920f7c250b6e91521481162d8bc` (before this record).
Consequence: those 53 settings take their target defaults on the target; the 7 settings outside the target Compose contract are recorded above. Acceptance covers these key-name dispositions only and no value.

## D-KEYCLOAK — Keycloak state not carried by the 26.0.8 CLI export

**Proposal, revised 2026-12-09.** The historical assumptions are replaced by a
target-only key replacement. The operator answered both earlier assumptions
UNKNOWN: whether SMTP was ever configured during the current source process
lifetime, and whether revoked-token persistence was ever disabled. They are
**not** recorded as confirmed. The resolution below does not depend on them.

The authenticated historical backup and the stopped historical Keycloak
container, with its H2 store in the container layer, are preserved unchanged.
Every excluded item stays recoverable from them. The export carries realms,
clients, users and credentials, realm signing keys, and the realm and user
`notBefore` values.

### Exclusions

| Item | Not carried | Expected consequence |
|---|---|---|
| Historical audit events | `EVENT_ENTITY`, `ADMIN_EVENT_ENTITY` | No pre-migration audit history in the target. User and admin events are disabled in both source realms (read-only check, 2026-12-09). |
| Online and offline sessions | Persisted user and client sessions | All sessions end. Every browser user and MCP client re-authenticates. |
| In-progress authentication flows | Authentication sessions, unredeemed codes | In-progress logins and device authorizations must restart. |
| Revocation state | `REVOKED_TOKEN` rows | Covered by the key replacement below, whatever the persistence history. The revoked-token start deadline still applies. |
| Single-use action-token markers | In-memory markers | Covered by the key replacement below, whatever the SMTP history. |

### Controlled target-only key replacement

The migration helper does this during the offline Keycloak conversion,
before any target token-serving start. This is the correction authorized
2026-12-09; it needs a release after `v0.4.0-rc.4`. It covers **every realm,
including `master`**:

1. The private import copy disables every imported key provider
   (`enabled=false`, `active=false`). Nothing is deleted.
2. It adds a replacement of the same generated type and algorithm, without
   key material. Keycloak generates fresh keys on import.
3. Providers holding imported key material fail closed.
4. After the import, a key-specific check must pass and its evidence is
   journaled. `start-target` and the Compose guard refuse any target start
   without it.

No administrator credential, live admin step or post-release window is
involved. The source is never touched: no source key rotation, no source
credential or SMTP change.

Keycloak 26.0.8 verifies tokens only with enabled keys (`KeyStatus.isEnabled()`
is ACTIVE or PASSIVE; `DefaultKeyManager.getKey` filters on it). Marking a key
passive is therefore **not** enough. After the old keys are disabled, every
token issued with an imported key fails verification:

| Token | Signing key | Invalidated |
|---|---|---|
| Access, ID tokens, including revoked ones and any lifespan override | realm RSA (RS256) | yes; old key IDs leave the JWKS |
| Refresh and offline tokens | `INTERNAL` HS512 | yes |
| Action tokens: password-reset, execute-actions, verify-email links, consumed or not | `INTERNAL` HS512 | yes; their check never reads `notBefore` |
| Client-registration access tokens | `INTERNAL` HS512 | yes; no DevLog component uses dynamic registration |

`notBefore` alone would not be enough: action tokens ignore it, and Core
validates JWTs locally against the JWKS.

**Preserved:** realm, user and client identities; OIDC subjects; password
credentials; client secrets; roles, groups, permissions and memberships;
issuer and audience; Core authorization. None of these involves realm signing
keys. **Ended:** every historical session, token and action link, and every
token the target issued before the replacement.

**Evidence: disposable test, 2026-12-09.** Exact image, synthetic realm, user,
client and SMTP sink. Not to be repeated.

- **Disabled imported keys:**
  - old access token: userinfo 401, introspection inactive;
  - revoked access token: rejected;
  - old refresh and offline tokens: 400;
  - 24-hour admin execute-actions link: action page before, 400 after;
  - all still rejected after a Keycloak restart.
- **Unchanged after the replacement:** the same password and client secret
  still authenticate, and the user ID, `sub` and issuer are unchanged.
- **Control, old keys left passive only:** old access, refresh, offline and
  action tokens all stayed valid.

**Current source state (read-only, 2026-12-09).** Checked on a private,
deleted copy of the H2 store:

- **SMTP:** realms `devlog` and `master` have no SMTP configuration, so the
  conversion's SMTP check will not block.
- **Source container:** `start-dev` since 2026-11-23, 0 restarts, no `KC_SPI_*`
  setting.

**Implementation evidence (2026-12-09).**
- **Real image.** Exact 26.0.8, disposable store, offline only:
  - the helper's import copy disabled and replaced all 4 `master` providers
    (RSA, RSA-enc, HMAC, AES);
  - after `kc.sh import` and `export`, the identity comparison excluding key
    providers matched, and the key-replacement check passed;
  - the comparison including key providers blocked, as expected;
  - the served JWKS shares no key ID with the source's.
- **Unit tests.** Every realm replaced; imported or missing material fails
  closed; only the planned change is accepted (still enabled, passive only,
  altered, missing or reused material, inactive, extra and missing providers
  all refused); start and Compose guard refuse without matching evidence.

**Why the helper and not an operator step.** With `v0.4.0-rc.4`, an operator
could replace keys only after `release-target`. Nothing would then stop normal
startup if the step failed, and host processes could reach target Keycloak and
Core by container IP until it was done. Doing it in the helper, before any
start, removes both gaps.

**Operator acceptance: ACCEPTED** (recorded 2026-12-12 from the operator's explicit statement in the Story 0297 session).
Bindings: the revised proposal of 2026-12-09 in this section; reviewed revision of this document SHA-256 `3ca9b26d8b4af57d11d3b398479d156551e6f920f7c250b6e91521481162d8bc` (before this record). The historical audit, session, flow and revocation state listed above is not carried; the historical backup and stopped source container remain the recovery source.
Consequence: every realm signing key is disabled and replaced before any target start; all sessions end and every browser user and MCP client must re-authenticate; in-progress logins restart; no historical access, refresh, offline or action token verifies on the target.
