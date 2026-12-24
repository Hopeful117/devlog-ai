# Validation Domain

## Overview

The Validation domain records the human decision made on an AI-generated
`ValidatableProposal`.

It is the approval boundary between a proposal and trusted project knowledge:
AI-generated content remains a proposal until a user explicitly accepts or
rejects it.

---

## Business Concept

A Validation answers:

> "What decision was made for this proposal, by whom, and why?"

Each validation belongs to exactly one proposal, and each proposal can have at
most one validation.

```text
Analysis
   |
   +-- ValidatableProposal (PROPOSED)
             |
             +-- Validation
                    |
                    +-- ACCEPTED
                    |       |
                    |       +-- proposal status: ACCEPTED
                    |
                    +-- REJECTED
                            |
                            +-- proposal status: REJECTED
```

---

## Validation Workflow

Only proposals with the `PROPOSED` status can be validated.

Only a human signed in through the DevLog web interface who owns the project may
decide here (ADR-094). Any other caller receives `403 PROPOSAL_DECISION_FORBIDDEN`.

The configured agent can also submit a batch the user confirmed in the MCP client, on
projects listed in `KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS` (empty by default). The batch
is recorded entirely or not at all; a refusal is `409 PROPOSAL_BATCH_REFUSED` and names
the proposal.

The owner submits one of the following decisions:

| Decision | Effect on the proposal |
| --- | --- |
| `ACCEPTED` | Changes its status to `ACCEPTED` |
| `REJECTED` | Changes its status to `REJECTED` |

The validation record and the proposal status update are performed in the same
transaction. A proposal that has already been decided cannot be validated
again.

The database also enforces this rule with a unique constraint on `proposal_id`.

---

## Validation Data

| Field | Description |
| --- | --- |
| `proposalId` | Identifier of the validated proposal |
| `decision` | Human decision: `ACCEPTED` or `REJECTED` |
| `validatedAt` | Timestamp automatically recorded when the validation is created |
| `channel` | `WEB`: decided by the signed-in project owner; `CLIENT_CONFIRMED`: submitted by the agent after a confirmation in the MCP client; `LEGACY`: recorded before ADR-094 |
| `decidedBy` | Account verified by Core; empty on `LEGACY` decisions |
| `validatedBy` | Unverified identifier once sent by the caller; `LEGACY` decisions only |
| `comment` | Optional explanation, limited to 2,000 characters |

---

## API

The domain currently exposes the following endpoints:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/validations` | Create a validation for a proposed proposal |
| `POST` | `/api/v1/projects/{projectId}/client-confirmed-decisions/preview` | Check a batch and read the content to confirm (MCP server) |
| `POST` | `/api/v1/projects/{projectId}/client-confirmed-decisions` | Record a confirmed batch (MCP server) |
| `GET` | `/api/v1/validations/{id}` | Retrieve a validation by its identifier |
| `GET` | `/api/v1/validations/proposal/{proposalId}` | Retrieve the validation associated with a proposal |

Example creation request:

```json
{
  "proposalId": "0f6f6d83-b6e3-4a1c-a2a8-7d59da755e7d",
  "decision": "ACCEPTED",
  "comment": "The proposal matches the project context."
}
```

---

## Responsibilities

The Validation domain is responsible for:

- Recording a human decision for a proposal.
- Refusing a decision from anyone but the project owner.
- Associating the decision with its verified author and optional comment.
- Updating the proposal status to `ACCEPTED` or `REJECTED`.
- Preventing a proposal from being validated more than once.
- Retrieving validations by their identifier or proposal.

The domain is not responsible for:

- Generating proposals or performing AI analysis.
- Deciding on behalf of a user.
- Promoting accepted proposal payloads into their target knowledge domain.
- Managing user identities or permissions.

Those responsibilities belong to the proposal, AI, knowledge-core, and
identity-related parts of the application.
