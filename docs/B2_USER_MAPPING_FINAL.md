# B2 — User Mapping Final (Supabase author → production PostgreSQL)

> ## ⚠️ SUPERSEDED — this run used the WRONG environment
>
> This report was produced against the **local Docker dev database** on the Windows
> workstation (`LAPTOP-4M7IMOV4`), not production. That container holds 56 users / 18
> courses and was created from `docker-compose.yml` + `docker-compose.gpu.yml`.
>
> See `docs/B2_PRODUCTION_ENVIRONMENT_VERIFICATION.md` for how the mix-up was found, and
> **`docs/B2_PRODUCTION_FINAL_VERIFICATION.md` for the authoritative result**, run on the
> OCI production VM (198 users / 24 courses — fingerprint matched exactly).
>
> **The conclusion below happens to be the same** (`match_count = 0`, B2 BLOCKED), but it was
> reached on the wrong data and carries no weight on its own. Cite the production report.
>
> One figure below is wrong for production: this file reports `is_admin = 0` for all users.
> **Production actually has 1 admin** — see the production report.
>
> Retained for audit trail only. Do not act on this file.

- Date: 2026-10-02
- Status: **SUPERSEDED** by `docs/B2_PRODUCTION_FINAL_VERIFICATION.md` (2026-10-02T06:17:58Z)
- Mode: **READ ONLY** — `SELECT` inside `BEGIN TRANSACTION READ ONLY` only
- Input report: `docs/B2_SUPABASE_AUTHOR_HASH.md`
- Target *(as queried — the wrong one)*: local dev PostgreSQL `course_advisor` (container `course-advisor-system-postgres-1` on the Windows workstation, pgvector/pgvector:pg16, PostgreSQL 16.15), table `public.users`

## Result

| Item | Value |
|---|---|
| **match_count** | **0** |
| target `public.users.id` | — (no match) |
| target `is_admin` | — (no match) |
| mapping deterministic | **Yes** (method is deterministic and verified; it simply yields no target) |
| **B2 status** | **BLOCKED** |

No user was created. No write of any kind was issued.

## Method

Normalization and hashing identical to the Supabase side:

```sql
encode(digest(lower(btrim(email::text)), 'sha256'), 'hex')
```

- `public.users.email` is of type `citext`; `::text` cast applied before `btrim`/`lower`, so the value hashed is byte-identical to the Supabase-side input.
- `digest()` resolved from `public` schema (pgcrypto installed). No extension was enabled, no `search_path` change.
- Searched by hash equality only — no name search, no UUID guessing, no email selected out.

### Pipeline verification (guards against a false negative)

```sql
encode(digest(lower(btrim('  TeSt '::text)),'sha256'),'hex')
  = '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08'   -- true
```

The pipeline reproduces the known SHA-256 of `test`, confirming `match_count = 0`
is a genuine absence of the author account — not a hashing or normalization mismatch.

## Supporting population facts (no identifiers)

| Metric | Value |
|---|---|
| `public.users` total rows | 56 |
| distinct `lower(btrim(email::text))` | 56 |
| rows with NULL email | 0 |
| rows with `is_active = true` | 56 |
| rows with `is_admin = true` | **0** |

Distinct normalized emails equal total rows, so no normalization collision exists and
any future match would be unambiguously one row.

## Why BLOCKED

1. The Supabase author (`email_sha256` `716e6e35…cc571`, same account for both `courses`
   and `news`) has **no corresponding row** in production `public.users`.
2. Independently, production currently has **zero** `is_admin = true` users, so even a
   successful match could not have produced an admin target.

Per the stop condition for `match_count = 0`, work halted here. Resolving this requires a
decision from the project owner about which production account should own the migrated
`courses` / `news` rows — that decision was not made or implied here.

## Queries used

```sql
BEGIN TRANSACTION READ ONLY;

SELECT count(*) AS match_count
  FROM public.users
 WHERE encode(digest(lower(btrim(email::text)),'sha256'),'hex')
     = '716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571';

SELECT id AS target_user_id, is_admin, is_active
  FROM public.users
 WHERE encode(digest(lower(btrim(email::text)),'sha256'),'hex')
     = '716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571';

SELECT count(*) AS total_users,
       count(DISTINCT lower(btrim(email::text))) AS distinct_norm_emails,
       count(*) FILTER (WHERE email IS NULL) AS null_emails
  FROM public.users;

COMMIT;
```

## Not done (by design)

No user creation, no production write, no INSERT/UPDATE/DELETE/DDL, no Migration 005 apply,
no data migration, no deploy/restart, no commit/push, no merge to `main`.

## Confirmation

**No real email address appears anywhere in this report** — only SHA-256 hex digests and
aggregate counts. No production user UUID is recorded (no match existed to record).
