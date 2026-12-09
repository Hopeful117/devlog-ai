# Story 0297 — Human disposition records

Status: **PENDING OPERATOR ACCEPTANCE.** Nothing below is accepted. These
records list key names, counts and identities only; no setting or secret value
appears. Acceptance is recorded only from the operator's explicit statement.
Under AC04 and AC05 each disposition still needs that approval, and
operational preservation is claimed only after the authorized migration has
run.

## D-CONFIG — 53 configuration settings excluded with target defaults

| Binding | Value |
|---|---|
| Source configuration fingerprint | `de24dfd16d142e2c4b2aab1477955ecdd51d4e55d4e6ede7311d73de14b1de9a` (rebound 2026-12-09; previously `827e4571437b3149230447ff63746881a34eeaf767e8d4515d0b516707a98522`) |
| Disposition file (private, outside Git) | `~/.config/devlog-ai/historical-migration/dispositions-de24dfd16d142e2c.json`, SHA-256 `49d09f1fc3f097913f5b5e09f6d97c32beba63971cc637b4eb0135b37bda4e68`, 53 keys (backend 32, ai-engine 21), all `EXCLUDE_TARGET_DEFAULT`. Same key set and dispositions as the earlier file (SHA-256 `23cb496f…`, fingerprint `827e4571…`). |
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

**Operator acceptance:** _not recorded_.

## D-KEYCLOAK — Keycloak state not carried by the 26.0.8 CLI export

The authenticated historical backup and the historical Keycloak container,
including its H2 store, are preserved unchanged. Every item below stays
recoverable from them. The export carries realms, clients, users and
credentials, realm signing keys, and the realm and user `notBefore` values.

| Item | Not carried | Expected consequence | Safeguard |
|---|---|---|---|
| Historical audit events | `EVENT_ENTITY`, `ADMIN_EVENT_ENTITY` | No pre-migration audit history in the target. The repository realm does not enable events; the real row count comes from the operational inventory. | Retain the backup and H2 store for audit and retention. |
| Online and offline sessions | Persisted user and client sessions (`PERSISTENT_USER_SESSIONS` is a default feature in 26.0.8) | Every session ends. Refresh and offline tokens stop working, so every browser user and MCP client must re-authenticate. | Expected re-authentication. Nothing becomes more permissive. |
| In-progress authentication flows | Authentication sessions, unredeemed authorization and device codes | Logins or device authorizations in progress at the stop fail and must restart. | The data is gone, so nothing can be redeemed. |
| Revocation state | `REVOKED_TOKEN` rows | Without a guard, an access token revoked at the source but unexpired would pass Keycloak's checks again. Core validates JWTs locally and never used this list. | **Implemented:** the journaled deadline `max(MAX(REVOKED_TOKEN.EXPIRE), sourceStoppedAt) + 60 s`; target token-serving start is refused before it. |
| Single-use action-token markers | In-memory single-use markers | A consumed password-reset or admin-sent action link could be reused until it expires. Admins can choose any per-request lifespan, so no setting bounds this. | **Implemented, fail closed:** conversion blocks if any realm has an SMTP server, since action tokens are delivered by e-mail. Otherwise the alternative is a separately authorized rotation of the action-token signing key. No key is ever rotated automatically. |

**Residual assumption, for the operator to confirm:**

1. **No action-token delivery.** No realm of the historical Keycloak had an
   SMTP server configured during the current Keycloak process lifetime. The
   lost markers cover only tokens consumed since that process started, and
   current settings cannot prove what was configured in the past.
2. **Revocation persistence.** Revoked-token persistence was never disabled.
   It is the default, and the conversion refuses any single-use-object SPI
   configuration.

**Operator acceptance:** _not recorded_.
