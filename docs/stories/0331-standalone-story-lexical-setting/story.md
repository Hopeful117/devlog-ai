# Story 0331 — Expose lexical Story search in the standalone installation

## Status

**IMPLEMENTED on 2027-01-02, awaiting human review. Not accepted.** The project owner authorized this Story on
2027-01-02. Nothing is published or installed, and nothing is turned on. Not registered in DevLog.

**DevLog preflight:** `get_documentary_engineering_context` at `82bfb65a` (no generation, no embedding) returned
Story 0311 among others and no constraint on the Compose file. The analysis comes from the repository.

## Problem

`devlog.retrieval.story-lexical.enabled` reads `RETRIEVAL_STORY_LEXICAL_ENABLED`, which only the development
`docker-compose.yml` passes to Core. The standalone Compose does not, so the installation cannot turn the search on
(needed by the target of Story 0329 for `STORY_DOCUMENT`).

## Change

The setting joins the optional settings of the standalone release, default `false`, on the model of Stories 0297 and
0322: `compose.yaml`, the ambient variables `compose.sh` removes, the runtime environment accepted by
`fresh_cutover.py`, and the settings of `historical_migration.py`. This is the lexical part of step 1 of Story 0314
Phase C.

## Activation is a separate decision

Story 0314 was accepted with "nothing is activated": Story search stays off, and "the owner can still decide to use
word search alone". Its measurement of word search (Story 0311), with one Story per question: 6/6 and 2/2 with close
vocabulary, 1/8 and 0/3 on paraphrases, and an irrelevant Story delivered on 1/3 and 1/1 of questions without one.
This Story does not change that decision.

## Acceptance Criteria

1. The standalone Core receives the setting from `.env`, `false` when absent.
2. An ambient shell value is ignored.
3. The existing standalone tests pass.

## Out of Scope

Semantic Story search, Story indexing, the other Story settings, turning the search on.
