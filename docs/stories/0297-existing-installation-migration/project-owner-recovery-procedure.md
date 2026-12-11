# Story 0297 — Project owner recovery: operator procedure

Status: prepared, not executed. Story 0297 remains IN_PROGRESS.

This procedure restores legitimate project ownership on the standalone
installation after the accepted project-owner identity gap (see
[accepted-gap-project-owner-identity.md](accepted-gap-project-owner-identity.md)).
It moves selected `PROJECT_OWNER` memberships from their orphaned principal to a
human account that the operator controls and has verified through Keycloak. It
does not reassign ownership to anyone else, does not create memberships, and
does not use a Keycloak admin credential.

Implementation: `recover-project-owner` in
`backend/.../provisioning/ProjectOwnerRecoveryCommand.java` and
`ProjectOwnerRecoveryService.java` (merged in PR #353, merge commit `8ffbf207`).
Invoked through `compose.sh` in the installation directory.

## Who the recipient is

- The recipient is **the installation operator's personal human account**, not a
  shared, service, or test account.
- The account must exist in the Keycloak realm `devlog` as a normal user with a
  verified email and a password the recipient chose.
- The operator confirms the account before any recovery runs. The agent never
  sets, reads, or stores a password.

## Part 1 — Create the recipient account (Keycloak console)

Performed by the operator in the Keycloak administration console for realm
`devlog`. Nothing here is automated.

1. Open the `devlog` realm, then **Users → Add user**.
2. Set username and email to the operator's own values. Mark **Email verified**.
3. Under **Required user actions**, add **Update Password**, so the recipient
   chooses their own password at first sign-in.
4. Save. Open the new user and copy the **ID** (a UUID). In Keycloak the OIDC
   `sub` claim equals this user ID. This UUID is the `DESTINATION` argument.
5. Keep this UUID; the operator confirms it matches the account before recovery.

Do not create a shared account, and do not give the recipient realm admin rights.

## Part 2 — Prove the recipient's identity (browser)

The recovery command accepts only a fresh **ID token** from the `devlog-core`
client, checked by Core for issuer, audience, `azp`, token type `ID`, a freshness
of at most 5 minutes, and an exact `sub` match with `DESTINATION`.

1. The recipient opens the DevLog frontend in a **private window** and signs in
   as the recipient account. They set their password at the Keycloak prompt.
2. In the browser developer tools, Network panel, find the token response from
   the Keycloak token endpoint (`.../realms/devlog/protocol/openid-connect/token`).
3. Copy only the `id_token` value. Do not copy access or refresh tokens.
4. Token lifetime is short. Run the apply step within minutes of copying; if it
   is refused as stale, sign in again and copy a new `id_token`.

The ID token is a credential for the duration of its validity. Do not paste it
into chat, tickets, logs, or shell history.

## Part 3 — Plan (read-only)

From the installation directory on the Core host:

```bash
./compose.sh recover-project-owner plan DESTINATION MEMBERSHIP_ID...
```

- `DESTINATION` is the recipient's Keycloak user ID (from Part 1).
- Each `MEMBERSHIP_ID` is a `project_memberships.id` of a `PROJECT_OWNER` row to
  move. Select only the memberships the operator has confirmed as orphaned.
- The plan prints a `Plan digest` and each change. Record the digest. Refusals
  (destination already a member of a selected project, previous owner equal to
  destination, unknown membership, installation mismatch) block the whole plan.

Stop here if the printed changes are not exactly the intended ones.

## Part 4 — Apply

```bash
./compose.sh recover-project-owner apply DESTINATION PLAN_DIGEST MEMBERSHIP_ID...
```

- On an interactive terminal, the wrapper prompts for the `id_token` with hidden
  input and passes it to Core on stdin.
- The digest must equal the digest from Part 3. A changed plan is refused.
- Core verifies the identity **before** opening a database session.
- Apply is transactional: the audit receipt, the membership updates, and the
  change rows commit together or not at all.
- Re-running with the same digest reports `Already applied` and changes nothing.

## Part 5 — Verify

1. Re-run `plan` for the same memberships: they must no longer be listed as
   orphaned owners.
2. Sign in as the recipient and open each recovered project. Confirm access.
3. Confirm an unrelated project is still denied to the recipient.
4. Keep the printed operation ID and digest with the operator's recovery
   evidence.

## Refusal messages to expect

| Message (abridged) | Meaning | Action |
|---|---|---|
| Identity proof was rejected | Token invalid, wrong audience, stale, or `sub` mismatch | Sign in again, copy a fresh `id_token` |
| requires the authorised plan digest | Digest missing on apply | Re-run plan, then apply with its digest |
| installation identity does not match | Wrong installation directory or ID | Run from the correct installation |
| Core database operation failed | Database not ready or transient failure | Check readiness, then retry the same request |

## Not covered here

- Any production update. See
  [standalone-update-v107-analysis.md](standalone-update-v107-analysis.md).
- Ownership reassignment beyond the memberships the operator selects.
- Creating memberships for new users.
