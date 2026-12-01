# B2 — Supabase Author Verification (Email Hash)

- Date: 2026-10-02
- Project ref: `hllnmkbpmwkrkrcnfbhs`
- Mode: Supabase MCP `read_only=true` (connected/authenticated; 13 tools, all read-only — confirmed by user via `/mcp`)
- Operations performed: `SELECT` only via `execute_sql` (no INSERT/UPDATE/DELETE/DDL, no extension/schema/search_path changes)

## Pre-check

| Item | Result |
|---|---|
| `digest()` available | Yes — `extensions.digest(text, text)` / `extensions.digest(bytea, text)` (pgcrypto, already installed) |
| Called as | Schema-qualified `extensions.digest(...)` — no `search_path` change |
| Hashing location | Inside PostgreSQL only; no email selected out to the client |

## Results

| Metric | Value |
|---|---|
| Distinct `created_by` in `public.courses` | 1 |
| Distinct `created_by` in `public.news` | 1 |
| `public.courses` rows with NULL `created_by` | 0 |
| `public.news` rows with NULL `created_by` | 0 |
| Distinct authors across both tables | 1 |
| **same_account** | **true** |

## Author hash (join `auth.users`, `sha256(lower(btrim(email)))`)

| source | auth_user_found | email_sha256 |
|---|---|---|
| courses | true | `716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571` |
| news | true | `716e6e356eaee38766ae1fd4c024029a42f3e3ae70d6f85f310ec1ceb73cc571` |

## Queries used

```sql
-- 1-3: counts + same_account
with c as (select distinct created_by from public.courses where created_by is not null),
     n as (select distinct created_by from public.news where created_by is not null)
select (select count(*) from c) as courses_distinct_created_by,
       (select count(*) from n) as news_distinct_created_by,
       ((select count(*) from c) = 1 and (select count(*) from n) = 1
          and (select created_by from c) = (select created_by from n)) as same_account;

-- 4-6: join auth.users, hash in PostgreSQL, output source + hash only
with a as (
  select 'courses' as source, created_by from (select distinct created_by from public.courses where created_by is not null) x
  union all
  select 'news', created_by from (select distinct created_by from public.news where created_by is not null) y
)
select a.source,
       encode(extensions.digest(lower(btrim(u.email)), 'sha256'), 'hex') as email_sha256
from a left join auth.users u on u.id = a.created_by;
```

## Not done (by design)

No production write, data migration, apply migration, deploy, commit, or push. No email or Supabase user UUID recorded.
