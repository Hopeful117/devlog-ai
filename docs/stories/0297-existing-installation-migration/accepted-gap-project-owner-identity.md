# Story 0297 — Accepted gap: project owner identity (rc.19 destination)

Status: **accepted by the operator on 2026-12-11** as a known gap. This record does not accept Story 0297 itself. Story acceptance remains a separate human gate, and Story 0297 stays IN_PROGRESS.

## Finding

After the operational cutover of the rc.19 destination (installation `devlog-cda8c6278d8748ec`, operation `26fa1aefc936401096c44452cfd60c96`), the migrated data could not be tied to a usable login identity:

- Core database (`devlog_ai`): 11 projects, 8 project memberships. Four memberships have role `PROJECT_OWNER`; they reference four distinct DevLog principal identifiers, and no other principal identifiers are recorded for owners.
- Migrated Keycloak (realm `devlog`): one user, a service account (`service-account-devlog-mcp-opencode`). No human user exists. No owner principal identifier matches a Keycloak user.
- Source Keycloak (stopped container `devlog-keycloak`, H2 store under `/opt/keycloak/data`, read-only copy): realm `devlog` had one user, the same service account; realm `master` had one administrator. None of the four owner principal identifiers matches a source Keycloak user.

## Search performed (read-only)

- Every `*-keycloak-data` volume, every `dlrestore-*` volume, `devlog-ai-v98-restore-data`, `devlog-ai-story-0227_*`, and the `devlog-ai_*` volumes: no Keycloak store contains the owner identifiers. The two source PostgreSQL volumes contain them, as DevLog principal identifiers in the Core schema.
- The filesystems of all 23 Keycloak containers on this machine (running, stopped, rehearsal, restore, source and target), read as export streams: no match.
- Not searched: Keycloak instances outside this machine, and the other Docker volumes that do not belong to DevLog. The owner's original identity provider is therefore not identified.

## Consequences

- The acceptance check "an existing user can log in on the target issuer and reaches their existing project; an unowned project is denied" cannot pass for the four migrated owners. It was not performed for them.
- The migrated projects have no verifiable owner in the target identity store. Access to them is not established by this migration.
- The OIDC redirect configuration was also incomplete at cutover (the live client accepted only the source frontend origin on port 18083). It was corrected by adding the origin `http://devlog.localhost:18092` to the client; this is a separate configuration change, recorded in the operator's console action.

## Options left open (not decided here)

1. Locate the original identity store outside this machine, export its users, and reattach the four owner identifiers.
2. Keep the projects without a verifiable owner and decide their access policy separately.
3. Recreate owner accounts and reassign project ownership. This changes authoritative data and needs its own authorization.

No owner identity was created, modified, or reassigned by this record. Keycloak identities, roles, clients and credentials were not changed beyond the redirect URI and web origin addition above.
