# B2 — Production Environment Verification

- Date: 2026-10-02
- Mode: **READ-ONLY INVESTIGATION** — `SELECT` inside `BEGIN TRANSACTION READ ONLY`; `docker ps` / `docker inspect` / `docker volume ls` (inspection only); config files read, never written
- Purpose: explain why `public.users` was previously ~198 / admin 1 but is now 56 / admin 0

> ## ✅ RESOLVED — followed up on the OCI production VM
>
> The diagnosis below was confirmed. Production was reached on 2026-10-02T06:17:58Z and every
> expected figure matched **exactly**: users 198, courses 24, course_documents 31,
> course_chunks 9039, chat_messages 6640.
>
> Result: **B2 = BLOCKED** on confirmed production — `match_count = 0`, hash pipeline
> self-test passed, no normalization collisions (198 distinct normalized emails / 198 users).
> See `docs/B2_PRODUCTION_FINAL_VERIFICATION.md`.
>
> **One finding in this report is now corrected:** section 6.4 called the expected
> `admin ≈ 1` unexplained. It was correct all along — **production has exactly 1 admin.**
> See the amended 6.4.

## Final classification

> ## **DIFFERENT_DATABASE_OR_ENVIRONMENT**

The database that was queried is **not** the environment the earlier fingerprint came from,
and no FastAPI production stack is running on this host at all.

---

## 1. PostgreSQL database identity

| Item | Value |
|---|---|
| `current_database()` | `course_advisor` |
| `current_user` | `postgres` |
| `inet_server_addr()` / `inet_server_port()` | NULL / NULL — connected over the container Unix socket via `docker exec`, so no TCP address is reported |
| `version()` | PostgreSQL 16.15 (Debian 16.15-1.pgdg12+2), x86_64-pc-linux-gnu |
| `pg_postmaster_start_time()` | 2026-09-29 22:08:09 UTC |
| Databases on this instance | `course_advisor` (114 MB), `postgres` (7.3 MB) — no second candidate |
| Non-system schemas | `public` only (9 base tables) |

## 2. Container / runtime identity

| Item | Value |
|---|---|
| Container | `course-advisor-system-postgres-1` (Up 2 days, healthy) |
| Image | `pgvector/pgvector:pg16` |
| Compose project / service | `course-advisor-system` / `postgres` |
| **Compose files that created it** | **`docker-compose.yml` + `docker-compose.gpu.yml`** |
| Network | `course-advisor-system_default` |
| Port binding | `127.0.0.1:5432 -> 5432/tcp` (loopback only) |
| Data volume | `course-advisor-system_pgdata` mounted at `/var/lib/postgresql/data` |
| Init binds | `db/schema.sql`, `db/20-roles.sh` (read-only mounts) |
| Started | 2026-09-29 22:08:08 UTC |

**Other containers on this host**

| Name | Image | Status |
|---|---|---|
| `course-advisor-system-ollama-1` | ollama/ollama:latest | Up 2 days (healthy) |
| `mko-local-pg` | pgvector/pgvector:pg16 | Exited (255) 8 days ago |
| `optimistic_khayyam` | pgvector/pgvector:pg16 | Exited (1) 6 weeks ago |

**No `backend`, `frontend` or `caddy` container is running.** The production application
stack is not up on this machine.

## 3. FastAPI production DB target (secrets redacted)

From `docker-compose.prod.yml`, service `backend`:

```
DB_HOST  = postgres            # compose service name on the prod network
DB_PORT  = 5432
DB_NAME  = course_advisor
DB_USER  = advisor_api         # not "postgres"
password = REDACTED            # supplied via an environment variable
```

Production therefore expects the `postgres` **service of `docker-compose.prod.yml`** — which
is not the container currently running. The queries in this verification ran as role
`postgres` through `docker exec`, not as `advisor_api` over the prod network.

No full DATABASE_URL, password, token or `.env` content is recorded here.

## 4. Current row-count fingerprint (queried container)

| Table | Rows |
|---|---|
| `public.users` | **56** |
| `public.users` where `is_active` | 56 |
| `public.users` where `is_admin` | **0** |
| `public.courses` | **18** |
| `public.course_documents` | **18** |
| `public.course_chunks` | **7301** |
| `public.chat_messages` | **1166** |

## 5. Previous expected fingerprint

| Table | Expected |
|---|---|
| `public.users` | ~198 |
| active users | ~198 |
| admin users | ~1 |
| `public.courses` | ~24 |
| `public.course_documents` | ~31 |
| `public.course_chunks` | ~9039 |
| `public.chat_messages` | ~6640 |

## 6. Differences found

### 6.1 Every count is lower — no overlap

| Metric | Expected | Current | Delta |
|---|---|---|---|
| users | ~198 | 56 | -142 |
| active users | ~198 | 56 | -142 |
| admin users | ~1 | 0 | -1 |
| courses | ~24 | 18 | -6 |
| course_documents | ~31 | 18 | -13 |
| course_chunks | ~9039 | 7301 | -1738 |
| chat_messages | ~6640 | 1166 | -5474 |

### 6.2 The expected fingerprint matches an on-disk dump, not this container

`D:\workspace\SCI_Advisor_database_main_20260924\SCI_Advisor_database_main.sql`
(dated 2026-09-24) was row-counted — **counts only, no row contents read out**:

| Table | Dump (2026-09-24) | Expected | Match |
|---|---|---|---|
| users | 197 | ~198 | yes, +/-1 |
| active users | 197 | ~198 | yes, +/-1 |
| courses | **24** | ~24 | yes, exact |
| course_documents | **31** | ~31 | yes, exact |
| chat_messages | 6632 | ~6640 | yes, +/-8 |
| admin users | **0** | ~1 | no |

Two exact matches and three near-matches identify the earlier fingerprint as that
2026-09-24 environment. The running container holds a **different, smaller dataset**.

### 6.3 The schema versions differ

| | Tables |
|---|---|
| Running container | chat_messages, chat_sessions, **course_chunks**, course_documents, courses, recommendations, user_profiles, user_requirements, users |
| 2026-09-24 dump | chat_messages, chat_sessions, **chat_answer_cache**, course_documents, courses, recommendations, user_profiles, user_requirements, users |

Eight tables are shared; each side has one the other lacks. These are **different schema
versions**, not merely different data. (The dump examined is the `..._main` export; a larger
`SCI_Advisor_database_full.sql.gz` also exists and was not opened.)

### 6.4 `admin ~ 1` matches neither environment examined here — but it was right

The running container has 0 admins **and so does the 2026-09-24 dump**, so at the time this
report was first written the expectation of one admin looked unexplained.

**Corrected 2026-10-02 after reaching production:** production has **`admin_users = 1`**.
The expected figure was accurate; it simply does not exist in either environment available
on the workstation. Putting the three side by side gives a coherent history:

| Environment | users | admins |
|---|---|---|
| 2026-09-24 dump | 197 | 0 |
| local dev container | 56 | 0 |
| **OCI production** | **198** | **1** |

Production is +1 user and +1 admin against the dump, consistent with the admin account
having been created after 2026-09-24.

Note that `match_count = 0` holds across the whole production table, so **the production
admin is not the Supabase author** — they are different accounts. That admin was correctly
not used as a fallback.

### 6.5 Note on the shared volume name

`docker-compose.yml` and `docker-compose.prod.yml` both declare a `pgdata` volume under the
same compose project, so on *this* host both would resolve to the single existing
`course-advisor-system_pgdata`. The expected dataset is therefore not sitting in a second
local volume — it lives on another host, or only in the dump files.

## 7. Impact on B2

1. **`B2_USER_MAPPING_FINAL.md` was produced against the wrong environment.** Its
   `match_count = 0` is arithmetically correct for the container that was queried, but that
   container is not the production target, so that file carries no weight on its own and is
   now marked SUPERSEDED.
   **Update 2026-10-02:** production has since been checked directly and returns
   `match_count = 0` as well, so **B2 = BLOCKED** is now established on real production —
   by `docs/B2_PRODUCTION_FINAL_VERIFICATION.md`, not by that earlier file.
2. **The mapping target column does not exist here.** `public.courses` in the running
   container has **no `created_by` column** (verified via `information_schema.columns`), so
   author mapping could not have been completed in this database regardless of the hash result.
3. `admin_users = 0` in this container is a property of the wrong dataset and should not be
   read as a production finding.

## 8. Recommended next action — all completed 2026-10-02

1. ~~**Identify the real production host.**~~ ✅ Done — OCI VM (hostname `stpnru`). All four
   required services (`backend`, `frontend`, `caddy`, `postgres`) are running there from
   `docker-compose.prod.yml`.
2. ~~**Re-run the fingerprint against that host.**~~ ✅ Done as role `advisor_api`. All five
   figures matched exactly (users 198, courses 24, course_documents 31, course_chunks 9039,
   chat_messages 6640) → `CONFIRMED_PRODUCTION`.
3. ~~**Resolve the `admin ~ 1` question.**~~ ✅ Done — production has 1 admin; see 6.4.
4. ~~**Re-run B2 user mapping.**~~ ✅ Done — `match_count = 0`. **B2 = BLOCKED.**
   `public.courses.created_by` is absent in production too, so Migration 005 remains a
   prerequisite regardless.

Full result: `docs/B2_PRODUCTION_FINAL_VERIFICATION.md`.

### Still open — needs an owner decision

- Confirm the Supabase author hash `716e6e35…cc571` corresponds to the email expected, e.g.
  `printf '%s' "<that email>" | sha256sum`. If it matches, the author genuinely has no
  production account; if it does not, the fault is upstream in the Supabase data.
- Decide which production account should own the migrated `courses` / `news` rows, or
  whether an account must be created through an approved process. No account was created
  and no fallback was chosen.

## 9. Not done (by design)

No INSERT / UPDATE / DELETE / DDL / CREATE / ALTER / DROP. No Migration 005 apply, no data
migration, no user creation, no role change, no Supabase write, no deploy, no restart, no
docker recreate, no `docker compose up/down`, no volume change, no edit to `.env`,
`docker-compose*.yml` or source code, no commit, push or merge. B2 status not modified.

## 10. Confirmation

No real email address, password, hash, token, secret or full DATABASE_URL appears in this
report — only aggregate counts, table/column names, container metadata and redacted
host/port/database/user values.
