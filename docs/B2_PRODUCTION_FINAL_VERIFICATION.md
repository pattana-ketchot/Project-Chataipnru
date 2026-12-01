# B2 Production Final Verification

- Executed: 2026-10-02T06:17:58Z (UTC)
- Host: OCI Production VM
- Mode: READ ONLY (all SQL run inside `BEGIN TRANSACTION READ ONLY` ... `ROLLBACK`; `transaction_read_only = on` verified)

---

## 1. Environment classification

**CONFIRMED_PRODUCTION**

- The postgres container was created from `docker-compose.prod.yml` (compose label checked)
- The backend's `DATABASE_URL` points at host `postgres:5432`, database `course_advisor`, user `advisor_api`, on the same Docker network (`course-advisor-system_default`)
- The fingerprint matches the expected production values exactly (section 4)

Note: backend and frontend were started with `docker-compose.prod.yml` plus a `docker-compose.staging.yml` overlay and pin files (`/home/ubuntu/release-2fdc6f2/compose.pin-*.yml`). The staging overlay contains no DB or postgres settings, so the backend still uses the production postgres.

## 2. Services found (`docker ps`, inspection only)

| Container | Service | Image | Status | compose config_files |
|---|---|---|---|---|
| course-advisor-system-backend-1 | backend | course-advisor-system-backend:2fdc6f2 | Up 3 days | prod.yml + staging.yml + pin-backend |
| course-advisor-system-frontend-1 | frontend | course-advisor-system-frontend:2fdc6f2 | Up 3 days | prod.yml + staging.yml + pin-backend + pin-frontend |
| course-advisor-system-caddy-1 | caddy | caddy:2-alpine | Up 9 days | docker-compose.prod.yml |
| course-advisor-system-postgres-1 | postgres | pgvector/pgvector:pg16 | Up 6 weeks (healthy) | **docker-compose.prod.yml** |
| course-advisor-system-ollama-1 | ollama (optional) | ollama/ollama:latest | Up 6 weeks (healthy) | docker-compose.prod.yml |
| course-advisor-system-webapi-1 | webapi (optional) | course-advisor-system-webapi | Up 9 days (healthy) | docker-compose.prod.yml |
| db-viewer | (not compose) | adminer:latest | Up 2 weeks | — |

All required services (backend, frontend, caddy, postgres) were found. Postgres volume: `course-advisor-system_pgdata`.

## 3. PostgreSQL identity

| Item | Value |
|---|---|
| current_database() | course_advisor |
| current_user | advisor_api (same role the backend uses) |
| version() | PostgreSQL 16.15 (Debian 16.15-1.pgdg12+2) on x86_64-pc-linux-gnu |

## 4. Fingerprint

| Metric | Actual | Expected | Result |
|---|---|---|---|
| total_users | 198 | ~198 | ✅ |
| active_users | 198 | — | — |
| admin_users | 1 | (report actual value only) | — |
| courses | 24 | ~24 | ✅ |
| course_documents | 31 | ~31 | ✅ |
| course_chunks | 9039 | ~9039 | ✅ |
| chat_messages | 6640 | ~6640 | ✅ |

## 5. `public.courses.created_by` check (information_schema)

**Not present.** Querying `information_schema.columns` for `public.courses.created_by` returned 0 rows.

## 6. match_count

- digest availability: `pgcrypto` 1.3 is installed in schema `public` (`public.digest(text,text)`, `public.digest(bytea,text)`); `search_path = "$user", public`. No CREATE EXTENSION or ALTER search_path was run, and every call used the schema-qualified `public.digest`.
- Pipeline self-test: `encode(public.digest(lower(btrim('  TeSt '::text)),'sha256'),'hex')`
  = `9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08` → **matches the expected value (true)**
- Target hash: `716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571`

**match_count = 0**

## 7. Target user id

**None.** The id/is_admin/is_active query returned 0 rows.

## 8. is_admin / is_active

N/A. No user matched.

## 9. Deterministic mapping

| Item | Value |
|---|---|
| total_users | 198 |
| distinct_norm_emails (`lower(btrim(email))`) | 198 |
| Normalization collision | None (every email is unique after normalization) |
| Hash pipeline | Correct (self-test passed), so match_count=0 is not a false negative from the pipeline |

The mapping is deterministic, but the Supabase author email **does not exist** in the production `public.users` table.

## 10. Final B2 status

# 🔴 BLOCKED

Reason: match_count = 0. The Supabase author email hash does not match any user in production.

According to the conditions:
- No user was created
- No fallback account was used (the existing admin was not used as a substitute)
- Verification stops here. Migration 005 / data migration was not run.

Next step (requires a decision from the owner): confirm whether the Supabase author's email is the same as the one used in production (for example, a different email or alias), or whether this user needs to be created through a separate process with explicit approval.

## 11. Safety confirmation

- [x] Every SQL statement ran inside `BEGIN TRANSACTION READ ONLY` and ended with `ROLLBACK`
- [x] No INSERT / UPDATE / DELETE / DDL / CREATE / ALTER / DROP
- [x] No CREATE EXTENSION and no ALTER search_path
- [x] Migration 005, data migration, Create User, Change Role and Supabase Write were not run
- [x] No deploy / restart / reboot / docker recreate / compose up-down / volume changes (`docker ps` / `docker inspect` only)
- [x] .env, docker-compose and production source code were not modified (only this report file was created)
- [x] No commit / push / merge
- [x] No real email, password, token, API key or full DATABASE_URL was output (the password was masked during inspection; no email was SELECTed)
