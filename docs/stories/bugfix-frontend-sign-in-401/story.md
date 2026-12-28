# Bugfix — The frontend calls Core without a usable token and gets 401

## Status

Implemented, waiting for human review in the pull request. The human authorized
this correction on 2026-12-28. It has no Story number and no DevLog registry
entry; allocating one is a human decision.

## Problem

The [roadmap](../../roadmap.md) recorded "frontend 401 and MCP 404 observations"
on 2026-12-21 without a diagnosis. They have two unrelated causes.

## Frontend 401

Logs of the installation used that day show eight browser refusals, all alike:
sign-in succeeds, Keycloak answers `POST /token` with 200, then
`GET /api/v1/projects` is refused with `AUTHENTICATION_FAILED`, which means no
token was sent. No refresh failed.

The site had been opened on `http://localhost:18092`. The standalone realm file
only allows `http://devlog.localhost:<port>`, so the browser cannot read the token
Keycloak returns. `keycloak-angular` writes the failure to the console and starts
the application anyway, which then calls Core without a token. The page said
"The project request failed. Please try again.", and trying again could not help.

This sequence was reproduced with the production build in Chromium against
simulated Keycloak and Core. The browser console of 2026-12-21 is not available,
so the blocked read is inferred for that day, not observed.

The same reproduction showed a second path to a 401: when the session could not
be renewed, requests still left with an expired token or none.

## MCP 404

Commit `27300dec` (2026-12-16) made Core treat the technical identifier it always
gives the MCP agent as an incomplete delegation, so the agent got 404 on its own
projects. This is defect D-8 of the
[HD-IL-13 plan](../../investigations/hd-il-13-ac35-ac36-plan.md), corrected by
[PR 445](https://github.com/Hopeful117/devlog-ai/pull/445) and covered by
`agentResolvedFromItsClientTokenReadsOnlyItsConfiguredProjects`. On 2026-12-28 the
retained installation answered MCP reads of `devlog-ai` normally. No 404 log of
2026-12-21 was examined: the match rests on the defect, its dates and its symptom.

A 404 on a project outside `KEYCLOAK_MCP_AGENT_PROJECTS` remains intended.

## Corrected behavior

| Situation | Before | Now |
|---|---|---|
| Standalone installation opened on `localhost` or `127.0.0.1` | 401 on every page | Same page on `devlog.localhost`, signed in |
| Sign-in did not complete | Request without a token, 401 | No request; the page says the user is not signed in |
| Keycloak refuses the renewal | Request without a token, 401, then sign-in page | Sign-in page, no request |
| Keycloak does not answer and the token expired | Expired token sent, 401 | No request; the page says the session was not renewed |
| Keycloak does not answer and the token is still valid | Request sent | Unchanged |

Core, Keycloak and their access rules are unchanged. The address correction
applies to every production build, including the Compose stack whose realm also
accepts `localhost`, but not to the development server.

## Known limitations

- Sections that show their own fixed error text do not display the new reason.
- A token that Core refuses although it has not expired, for example after
  Keycloak changed its keys, still needs a page reload.
- The retained installation does not have this change until its next update.
