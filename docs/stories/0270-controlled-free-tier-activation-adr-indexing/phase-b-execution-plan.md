# Story 0270 — Phase B Execution Plan (prepared, NOT authorized)

**Nothing in this document has been executed.** It refines the runbook in the
[Implementation Plan §7](implementation-plan.md) using the operational state
observed **read-only** on 2026-12-01, with Phase A merged in `main` at
`0a041de0`. Each step that mutates anything needs the explicit Phase B
authorization named in the [Activation Decision Record](activation-decision-record.md).

## 1. Prerequisites

| # | Prerequisite | Status on 2026-12-01 |
|---|---|---|
| R1 | Phase A merged | **Met.** PR #260 merged at `0a041de0`, CI green. |
| R2 | Activation Decision Record completed and signed | **Met (2026-12-01).** The owner's answers were transcribed: no billing and Free tier verified; ADRs and queries accepted; quotas not shown, multi-day run accepted; internal use; migrations and reindex authorized after backup. The record is signed. |
| R3 | Stories 0266/0267 acceptance and the 0266 status divergence settled (P7) | **Met (2026-12-01).** The owner accepted both; the Story records are updated; DevLog shows 0266 `COMPLETED` (`a836fb44`) and 0267 `COMPLETED` (`fd23afb2`). |
| R4 | DevLog canonical base commit of Story 0270 corrected | **Met (2026-12-01).** A guarded one-row SQL fix, authorized by the owner, set it to `ddd1745fd65696df93202175631539bc72be220f`; DevLog confirms. See the Story status record. |
| R5 | Operational database collation mismatch decided | **Decided (2026-12-01): option (a).** `REINDEX` plus `REFRESH COLLATION VERSION` after the backup, executed only under the Phase B authorization. |
| R6 | Durable location for deployment overrides | **Met (2026-12-01).** Copied unchanged to `~/.config/devlog-ai/compose/` (directory 700, files 600, SHA-256 verified against `/tmp/opencode`). Running containers are untouched. |
| R7 | Explicit, separate Phase B authorization for one run | **Given (2026-12-01)** for exactly one run with the full scope (backup, maintenance, two-service redeploy, sync, readiness, dry run, indexing, ADR semantic enablement). |

## 2. Operational baseline (observed read-only; no change made)

| Item | Observed |
|---|---|
| Compose project | `devlog-ai`, assembled from **several Compose files** |
| `devlog-backend` | image `devlog-ai-backend:story0265-8c026450` (predates 0266–0270); health `UP` |
| `devlog-ai-engine` | image `devlog-ai-ai-engine:story0264-4d69b083`; `LLM_PROVIDER=openai_chatgpt`, `EMBEDDING_PROVIDER` empty, no embedding or Gemini key |
| `devlog-postgres` | `pgvector/pgvector:pg17`, volume `devlog-ai_devlog-postgres-data`, started from `/tmp/opencode/devlog-ai-story-0227/docker-compose.yml` |
| `devlog-frontend`, `devlog-keycloak` | separate Compose files (`/tmp/opencode/devlog-ai-story-0227`, the main checkout) |
| Backend overrides in effect | `/tmp/opencode/devlog-ai-story0264-deploy-disabled.yml`, `/tmp/opencode/story265-backend-deploy.yml`, `/tmp/opencode/story265-backend-auth-agent-id.yml` |
| Settings carried **only** by those overrides | Query Understanding disabled; repository observation disabled; `KEYCLOAK_MCP_AGENT_PRINCIPAL_ID`; retrieval flags off; image pins |
| Flyway version | **V102**, so V103 (quota), V104 (vector space) and V105 (chunks) are pending |
| Retrieval state | 0 `retrieval_documents`, 0 ADR coverage rows, 0 pending queue entries: a clean slate |
| `devlog-ai` source | `7819103b-37e7-4e15-95ec-fff9a12d21e4` (Git, active), ingested at **`4e0391d7`**, behind `main` |
| Database warning | `devlog_ai` collation version mismatch: created with 2.41, OS provides 2.36 |

## 3. Blocking items that need a human decision before the run

- **B1 — Decision Record (R2).** **Resolved:** completed and signed on
  2026-12-01.
- **B2 — P7 reconciliation (R3).** **Resolved:** both Stories accepted on
  2026-12-01 (see §6).
- **B3 — DevLog record (R4).** **Resolved** by an owner-authorized SQL
  correction (see R4). Correct the Story 0270 base commit in DevLog. The
  agent's tool cannot do it, because DevLog rejects a second transition.
- **B4 — Collation mismatch (R5).** **Decided: (a).** V103–V105 create B-tree indexes on
  `VARCHAR` columns (`vector_space_id`, `chunk_hash`, `chunker_version`, quota
  `provider`/`scope_id`), which depend on collation. Options:
  - **(a) Recommended.** After the backup, in the same maintenance window:
    `REINDEX DATABASE devlog_ai;` then
    `ALTER DATABASE devlog_ai REFRESH COLLATION VERSION;`. This is a separate
    authorized maintenance step.
  - **(b)** Proceed without it, accepting the pre-existing risk on text
    indexes.
- **B5 — Volatile overrides (R6).** **Resolved:** `<DURABLE>` =
  `~/.config/devlog-ai/compose`. The three override files live in `/tmp`
  and carry live settings. Recommended: copy them unchanged to a durable,
  non-repository location (for example `~/.config/devlog-ai/compose/`), and
  reference them from there. Never commit them: one carries a principal
  identifier.
- **B6 — Stale ingestion.** ADR indexing uses the **ingested** revision
  (`4e0391d7`). Indexing the current corpus needs a history sync first. That is
  an ingestion action, so the Phase B authorization must include it.
- **B7 — Scope of the redeploy.** Only `backend` and `ai-engine` are rebuilt
  and recreated (`--no-deps`). Postgres, the frontend and Keycloak are not
  touched.

## 4. Execution sequence (each stage stops on any deviation)

The placeholders are `<DURABLE>` (`~/.config/devlog-ai/compose`, per B5), `<DEPLOY>` (a dedicated
checkout of `0a041de0`) and `<BACKUPS>`.

### Stage 0 — Freeze and back up (no service change)

```bash
docker inspect devlog-backend devlog-ai-engine --format '{{.Name}} {{.Config.Image}}'
mkdir -p <BACKUPS>
docker exec devlog-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > <BACKUPS>/devlog_ai-pre-v103.dump
pg_restore --list <BACKUPS>/devlog_ai-pre-v103.dump | wc -l
```

Record the rollback images (`story0265-8c026450`, `story0264-4d69b083`) and
the dump size and entry count. Then apply B4(a), as decided, after checking the dump:

```bash
docker exec devlog-postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "REINDEX DATABASE devlog_ai;" -c "ALTER DATABASE devlog_ai REFRESH COLLATION VERSION;"'
```

Check that the collation warning no longer appears on a fresh `psql`
connection.

### Stage 1 — Deploy `0a041de0` with everything configured but indexing off

1. `git worktree add <DEPLOY> 0a041de0`. Copy the overrides to `<DURABLE>`
   (B5).
2. Create `<DURABLE>/phase-b-activation.yml`, a local file that is never
   committed. It overrides image tags to `devlog-ai-backend:main-0a041de0` and
   `devlog-ai-ai-engine:main-0a041de0`, and sets:
   - **backend:** `RETRIEVAL_EMBEDDING_MODEL=gemini-embedding-2`, the
     `RETRIEVAL_EMBEDDING_SPACE_*` Gemini values, the quota provider `gemini`
     and scope label, `RETRIEVAL_SEMANTIC_ENABLED=false`, and every
     `RETRIEVAL_ADR_*` flag set to `false`
   - **ai-engine:** `EMBEDDING_PROVIDER=gemini` and
     `EMBEDDING_API_KEY: ${GEMINI_EMBEDDING_API_KEY:?GEMINI_EMBEDDING_API_KEY is not set}`.
     The key is stored by the owner in `/home/ludo/workspace/devlog-ai/.env`
     (owner decision, 2026-12-01; placeholder prepared on line 43, mode 600,
     gitignored). It is never pasted into chat, logs or commits. The variable
     name is deliberately one that `docker-compose.yml` does not read, so only
     this overlay exposes it, and a plain `docker compose up` can neither crash
     the AI Engine (key without provider) nor activate Gemini.

   It must come **last** in the `-f` list, because the 0264 override hard-codes
   empty embedding variables.
3. Build and recreate only the two services:
   ```bash
   cd <DEPLOY>
   docker compose -p devlog-ai --env-file /home/ludo/workspace/devlog-ai/.env \
     -f docker-compose.yml \
     -f <DURABLE>/devlog-ai-story0264-deploy-disabled.yml \
     -f <DURABLE>/story265-backend-deploy.yml \
     -f <DURABLE>/story265-backend-auth-agent-id.yml \
     -f <DURABLE>/phase-b-activation.yml \
     build backend ai-engine
   # same -p/--env-file/-f list:
   ... up -d --no-deps backend ai-engine
   ```
   **Before `up`**, render `... config` with the same list and compare the
   `backend` and `ai-engine` environments with `docker inspect` of the running
   containers. The only allowed differences are the image tags and the Phase B
   variables. The current containers were created without a `.env` in their
   Compose directory, so any other variable that changes through `--env-file`
   (credentials, URLs) stops the run until it is reviewed. Never print the
   key: compare variable names, and values only for non-secret keys.
4. Check:
   - health `UP` and Flyway `max(version) = 105`
   - Query Understanding and repository observation still disabled
     (`docker inspect` environment)
   - MCP authentication still working (one `resolve_engineering_story` call)
5. Run the history sync for `devlog-ai` (B6). Indexing is still off, so
   nothing is scheduled. Check that the ingested revision is the current
   `main`.
6. **Readiness (agent, MCP — Phase A3):** `get_adr_indexing_readiness`
   (`projectSlug=devlog-ai`) must be `READY`. The flags are informative.
   Record the full response. **Any `BLOCKED` stops the run.**

### Stage 2 — Plan and index

1. Set `RETRIEVAL_ADR_INDEXING_ENABLED=true` and
   `RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED=true` in `phase-b-activation.yml`,
   then `up -d --no-deps backend`.
2. **Dry run (agent, MCP):** `plan_adr_indexing`. Record the chunks, reusable chunks,
   provider calls, digest and verdict. The free-tier limits are unknown
   (Decision Record Q3), and a multi-day run is accepted: quota suspensions are
   waited out, never forced.
3. **Index (agent, MCP):** `start_adr_indexing`. The human's only action is
   approving the tool call.
4. **Monitor (agent, MCP):** `get_adr_indexing_status` returns the coverage
   (status, expected and indexed chunks, planned provider calls, last error),
   the queue totals of the generation and the quota scope state. No SQL.
   A quota suspension is normal: wait. Never force-resume repeatedly. A manual
   recovery probe, only if a suspension requires one, goes through
   `resume_embedding_quota` (tool-call approval and operator authority). Stop on
   `INCOMPLETE`, unless the cause is understood and a retry is re-authorized.

### Stage 3 — Enable ADR semantic retrieval and verify

1. Once coverage is `COMPLETE`, set `RETRIEVAL_ADR_SEMANTIC_ENABLED=true` and
   run `up -d --no-deps backend`.
2. Make one design-question context request through MCP
   (`get_engineering_context`), and record that semantic ADR candidates appear
   alongside lexical ones (AC11).
3. Human after-check in the Google console: the tier is still Free, there is
   still no billing account, and the usage matches the plan (AC10).

## 5. Rollback

- **Soft (normal):** set the ADR flags to `false` and `EMBEDDING_PROVIDER` to
  empty in `phase-b-activation.yml`, then `up -d --no-deps backend ai-engine`.
  The semantic ADR channel becomes empty, lexical retrieval is unchanged, and
  the projection is kept (AC12).
- **Images:** recreate with the recorded `story0265`/`story0264` images and the
  original override list. V103–V105 are additive; Flyway's default
  `*:future` ignore is expected to let older code start on V105, and should be
  verified during the rollback rehearsal.
- **Full:** stop the backend, then `pg_restore --clean` from the Stage 0 dump.
  Use this only if data is damaged.
- **Billing ever found linked:** soft rollback immediately, then
  investigate.

## 6. P7 — reconciliation of Stories 0266/0267 (resolved 2026-12-01: both accepted)

| Story | Repository record | DevLog | Prepared action if you accept it |
|---|---|---|---|
| 0266 Gemini provider | `IN_PROGRESS`, not accepted | `COMPLETED` (target `a836fb44`) | Record the acceptance in `story.md` (status ACCEPTED, date). DevLog already matches. |
| 0267 Quota suspension | `IN_PROGRESS`, not accepted | `IN_PROGRESS` | Record the acceptance in `story.md`, then `complete_story_implementation` with target `fd23afb21929a472c21311b66a53b6a568f399ad` (last 0267 commit: validation record). |

If you do **not** accept 0266, its DevLog `COMPLETED` status is wrong and needs
a human correction in DevLog. Phase B would then exercise unaccepted code; that
is possible only if Decision Record Q5 explicitly accepts it.

## 7. Evidence to record in the Story after the run

- Readiness response (Stage 1.6).
- Plan (chunks, reusable chunks, provider calls, digest).
- Final coverage row.
- Queue totals.
- Quota events (suspensions and probes).
- Images and Flyway version.
- The AC11 context-request excerpt (candidate references only).
- The human billing and usage attestation.
- Any deviation.

No key, no chunk text and no full question text are recorded.

## 8. Run log — 2026-12-01 (authorized run, HALTED in Stage 1)

**Stage 0 — completed.**

- Rollback images recorded: `devlog-ai-backend:story0265-8c026450`,
  `devlog-ai-ai-engine:story0264-4d69b083`.
- Backup `~/backups/devlog-ai/devlog_ai-pre-v103-20261201T202841.dump`
  (284 MB, mode 600). Verified: 56 of 56 tables, no `pg_dump` error.
- B4 applied: `REINDEX DATABASE` and `REFRESH COLLATION VERSION` (2.41 → 2.36).
  A fresh connection no longer warns.

**Stage 1 — deployed, then halted.**

- **Configuration check stopped the first attempt (by design).** Without the
  env file, the recreate would have emptied `DEVLOG_SERVICE_AUTH_SECRET`,
  `DEVLOG_CREDENTIAL_ENCRYPTION_KEY`, `DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET`
  and other values, and changed `DEVICE_BASE_URL`.
  - Root cause: the containers had been created with
    `/home/ludo/workspace/devlog-ai/.env` (Compose label), plus three values
    from the shell.
  - Fix: `~/.config/devlog-ai/bin/phase-b-compose.sh` uses that env file and
    carries over `DEVLOG_MCP_HUMAN_CONFIRMATION_SECRET`, `DEVICE_BASE_URL` and
    `KEYCLOAK_MCP_AGENT_PROJECTS` from the running backend, without displaying
    them.
  - After the fix, the diff contained only the Phase B variables. Ports,
    volumes, network, command and container names were identical.
- Images `devlog-ai-backend:main-0a041de0` and
  `devlog-ai-ai-engine:main-0a041de0` were built. Only `backend` and
  `ai-engine` were recreated (`--no-deps`).
- Checks:
  - health `UP` in about 18 s
  - Flyway V103 → V105 applied (84 ms), database at **105**
  - Query Understanding and repository observation still disabled
  - `DEVICE_BASE_URL` and the MCP agent principal preserved
  - MCP authentication working
  - AI Engine descriptor matched the Gemini space with the credential set
- **History sync (B6): blocked by a pre-existing defect.**
  - A first manual `sync_project_history` call used a revision SHA that the
    agent had not verified. It failed with HTTP 500 and had no effect; the real
    SHA is `0a041de0df34c0fe091e7b97e2ec8b1395fa627c`.
  - The backend's `ScheduledRepositoryChangeDetector` then scheduled the sync
    `4e0391d7 → 0a041de0` by itself.
  - Every sync job fails with `IllegalArgumentException: Story has no
    canonical title heading:
    docs/stories/0256-devlog-companion-stabilization-installation/story.md`.
    There have been 212 failed jobs since 2026-11-28 (the last `COMPLETED` job
    was on 2026-11-28). The source remains at `4e0391d7`. This predates Story
    0270.
- **Deviation: project-wide indexing path not gated — run halted.**
  - `RetrievalIndexingEventListener` queues INSIGHT, STORY and DECISION entries
    on every acceptance or status change.
  - `RetrievalIndexingQueueProcessor` processes them every 30 s, regardless of
    any retrieval flag (15 STORY entries failed this way on 2026-11-30/12-01,
    for lack of a provider).
  - With Gemini configured, the next such event would have sent Insight, Story
    or Decision text to Google. That is outside Decision Record Q2 (ADRs and
    queries only) and outside the content guard. Phase A D2 covered the query
    channel but not this queue.
- **Soft rollback applied to `ai-engine` only:** `EMBEDDING_PROVIDER` and
  `EMBEDDING_API_KEY` are emptied in the overlay, and the service was
  recreated. The descriptor now reports no provider.
- **Evidence that nothing was sent:**
  - 0 embedding quota scopes and 0 call leases (every embedding call takes a
    lease)
  - 0 vectors, 0 chunks
  - 0 embedding-related backend log lines
  - 0 pending queue entries at the time of rollback

**Resulting state.** Backend `main-0a041de0` (database V105, Gemini space
configured, every ADR and semantic flag off). AI Engine `main-0a041de0`
without an embedding provider. Postgres, the frontend and Keycloak are
untouched. The Phase B run is halted. Resuming it requires:

1. Gating the project-wide indexing queue (listener and/or processor) behind
   `devlog.retrieval.semantic.enabled`. This is a code change, and needs its
   own authorization.
2. Fixing, or deliberately bypassing, the ingestion failure on Story 0256's
   title heading, or deciding to index ADRs at the stale ingested revision
   `4e0391d7`.
3. A renewed go from the owner, because the authorized run stopped on a
   deviation.
