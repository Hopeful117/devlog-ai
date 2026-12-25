# Story 0303 — Proposal decision authority

**Status:** Accepted by the human project owner on 2026-12-24 and merged (PR 470).
**Type:** Security change (step 2 of [ADR-094](../../decisions/ADR-094.md)).
**Authorization:** direct human authorization of this scope on 2026-12-24. This Story is not registered in DevLog yet.

## Problem

`POST /api/v1/validations` accepted a decision from any authenticated caller, on any project, and recorded the
reviewer identifier sent in the request. A decision that creates trusted knowledge (ADR-006) could therefore be taken
by someone without rights on the project, and its recorded author was never verified.

## Scope

1. Core accepts a decision only from a human signed in through the DevLog web interface who owns the project.
   Agents, delegated tokens and other clients are refused, with the reason.
2. Core records the principal it verified, its kind and the `WEB` channel. A reviewer sent by an older client is ignored.
3. Migration V112 adds columns and rewrites no decision. Existing decisions become `LEGACY`: their reviewer
   identifier stays, and is never presented as verified.
4. The web interface no longer generates a local reviewer identifier and shows the origin of each decision.
5. The MCP tool `validate_proposal` no longer sends a reviewer. Its refusal points to the web interface.

## Acceptance criteria

- AC1: without a principal → 401; agent, delegated or foreign-client token → 403; reader or non-member → 403; the
  proposal is unchanged in every case.
- AC2: ownership is checked before the proposal's state is revealed.
- AC3: the owner's decision is recorded with the verified principal, whatever reviewer the request contains.
- AC4: on PostgreSQL, V112 preserves existing decisions and the database refuses inconsistent identities.
- AC5: the previous Core version can still record a decision on the migrated schema, as `LEGACY`.
- AC6: the web interface shows the refusal reason and distinguishes verified from older decisions.

## Consequences

- A project without an owner can no longer have its proposals decided. Assign its owner with the existing ownership
  assignment command before, or together with, the installation update.
- An installation without sign-in resolves no principal, so it cannot record decisions.

## Out of scope

- The confirmation dialog in Claude, the client-confirmed channel, atomic batches and the content digest (ADR-094,
  next step).
- Project access checks on reading and creating proposals (`/api/v1/proposals/**`, proposal review).
- Assigning owners and updating the permanent installation.
