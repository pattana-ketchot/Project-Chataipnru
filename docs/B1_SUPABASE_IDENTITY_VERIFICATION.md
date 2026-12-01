# B1 — Supabase Identity Verification (M1 / M2 / N1)

- Date: 2026-10-03
- Scope: close blockers **M1**, **M2**, **N1** from `B1_ACTIVE_USER_MAPPING_DESIGN.md`
  (that design file lives in `D:\workspace\course-advisor-system-mko2\docs\`, not in this repo)
- Mode: **READ ONLY** — live Supabase MCP, `SELECT` only

## Summary

| Blocker | Status |
|---|---|
| **M1** — Supabase-side hash comparison | ✅ **RESOLVED** |
| **M2** — `digest()` schema on Supabase | ✅ **RESOLVED** |
| **N1** — B2 normalization confirmation | ✅ **RESOLVED** |

| Key figure | Value |
|---|---|
| `auth_users` | **3** |
| `users_with_email` | **3** |
| `distinct_normalized_email_hash` | **3** |
| `duplicate_normalized_email_hash` | **0** |
| `privileged_accounts` | **2** |
| `historical_author_label` | **S2** |
| `same_account` | **true** |

---

## 1. MCP read-only status

| Gate | Result |
|---|---|
| connected | ✅ Yes — 13 tools available |
| authenticated | ✅ Yes |
| `read_only=true` in config | ✅ Yes — verified in `.mcp.json` this round |

URL (project ref redacted):

```
https://mcp.supabase.com/mcp?project_ref=<PROJECT_REF>&read_only=true&features=docs%2Caccount%2Cdatabase%2Cdebugging%2Cdevelopment%2Cfunctions%2Cbranching
```

All three gate conditions were met before any query ran. Read-only was **not** probed with a
write statement — only `SELECT` was used, three statements in total.

## 2. `digest()` schema — **M2 = RESOLVED**

| Item | Value |
|---|---|
| Extension | `pgcrypto` — already installed; nothing was enabled |
| Schema | **`extensions`** |
| Call style | schema-qualified `extensions.digest(...)` |

Confirmed live this round: every query below called `extensions.digest(...)` and executed
successfully, which demonstrates the function resolves in that schema. No `CREATE EXTENSION`
and no `search_path` change were issued.

Note the asymmetry with the other database: on **production PostgreSQL** `digest()` lives in
`public`, on **Supabase** it lives in `extensions`. A query written for one side must be
re-qualified for the other.

## 3. Aggregate counts (live)

| Metric | Value |
|---|---|
| `auth_users` | **3** |
| `users_with_email` | **3** |
| `distinct_normalized_email_hash` | **3** |
| `duplicate_normalized_email_hash` | **0** |

Every account has an email, and all three normalize to distinct hashes — **no normalization
collision on the Supabase side**. Combined with the production side (198 distinct / 198
users, recorded in `B2_PRODUCTION_FINAL_VERIFICATION.md`), a hash match between the two
databases can only ever be 0 or 1 rows. **Ambiguity is impossible in either direction.**

```sql
WITH h AS (
  SELECT encode(extensions.digest(lower(btrim(email)), 'sha256'), 'hex') AS hh
  FROM auth.users
  WHERE email IS NOT NULL AND btrim(email) <> ''
)
SELECT (SELECT count(*) FROM auth.users)                        AS auth_users,
       (SELECT count(*) FROM h)                                 AS users_with_email,
       (SELECT count(DISTINCT hh) FROM h)                       AS distinct_normalized_email_hash,
       (SELECT count(*) FROM (SELECT hh FROM h GROUP BY hh HAVING count(*) > 1) d)
                                                                AS duplicate_normalized_email_hash;
```

## 4. Privileged accounts — **M1 = RESOLVED**

Criterion: `role IN ('admin','editor') AND status = 'approved'`, joining `auth.users` to
`public.user_profiles`.

| label | role | status | email_hash_prefix | historical author |
|---|---|---|---|---|
| **S1** | `admin` | `approved` | `66067ef9e155` | no |
| **S2** | `admin` | `approved` | `716e6e356eae` | **yes** |

`privileged_accounts = 2`. No account holds the `editor` role, although half the RLS policy
set refers to it; no status other than `approved` exists.

Labels are assigned by `row_number() OVER (ORDER BY full_hash)`, so S1/S2 are stable across
re-runs as long as the accounts are unchanged.

## 5. Historical author — **S2**

| Item | Value |
|---|---|
| `courses` distinct `created_by` | **1** |
| `news` distinct `created_by` | **1** |
| `courses` rows with NULL `created_by` | 0 |
| `news` rows with NULL `created_by` | 0 |
| **same_account** | ✅ **true** |
| **historical_author_label** | **S2** |
| role | `admin` |
| status | `approved` |
| email_hash_prefix | `716e6e356eae` |

All `courses` and `news` content was created by one account, and that account is **S2** — a
privileged account, consistent with RLS restricting writes on both tables to `admin`/`editor`.

### How the label was decided

The author was matched to S1/S2 by comparing the **full SHA-256 inside SQL**
(`l.full_hash IN (SELECT full_hash FROM author_hash)`). The 12-character prefix in the
tables above is for display only and was **not** used as the deciding comparison.

```sql
WITH priv AS (
  SELECT encode(extensions.digest(lower(btrim(u.email)), 'sha256'), 'hex') AS full_hash,
         p.role, p.status
  FROM public.user_profiles p
  JOIN auth.users u ON u.id = p.user_id
  WHERE p.role IN ('admin','editor') AND p.status = 'approved'
),
labeled AS (
  SELECT 'S' || row_number() OVER (ORDER BY full_hash) AS label, full_hash, role, status
  FROM priv
),
author_ids AS (
  SELECT DISTINCT created_by FROM public.courses WHERE created_by IS NOT NULL
  UNION
  SELECT DISTINCT created_by FROM public.news    WHERE created_by IS NOT NULL
),
author_hash AS (
  SELECT encode(extensions.digest(lower(btrim(u.email)), 'sha256'), 'hex') AS full_hash
  FROM author_ids a JOIN auth.users u ON u.id = a.created_by
)
SELECT l.label, l.role, l.status,
       left(l.full_hash, 12) AS email_hash_prefix,
       (l.full_hash IN (SELECT full_hash FROM author_hash)) AS is_historical_author
FROM labeled l
ORDER BY l.label;
```

## 6. Normalization confirmation — **N1 = RESOLVED**

The B2 round used this expression, recorded verbatim in `docs/B2_SUPABASE_AUTHOR_HASH.md`:

```sql
encode(extensions.digest(lower(btrim(u.email)), 'sha256'), 'hex')
```

**Normalization = `lower(btrim(email))`** — identical to the expression used live this round,
with the hash computed inside PostgreSQL; no email was ever selected out to a client.

### Why this matters

N1 warned that if B2 had hashed the raw email, its `NO_MATCH` could be a false positive —
the design doc notes rows stored with uppercase characters, precisely the group that would be
missed. **That risk does not apply.** Both sides used the same normalization:

| Side | Expression |
|---|---|
| Supabase | `extensions.digest(lower(btrim(u.email)), 'sha256')` |
| Production PostgreSQL | `public.digest(lower(btrim(email::text)), 'sha256')` |

The `::text` cast on the production side is required because `public.users.email` is
`citext`; it does not change the bytes hashed. Both sides also passed the same pipeline
self-test — hashing `'  TeSt '` returned the known SHA-256 of `test` — so neither result was
a computation artifact.

**The B2 `NO_MATCH` stands.** See `docs/B2_PRODUCTION_FINAL_VERIFICATION.md`.

## 7. Blocker status

### M1 = ✅ RESOLVED

Live Supabase `SELECT` produced all four aggregates, both privileged accounts with their
hash prefixes, and the historical author's label (**S2**), matched on full SHA-256 inside SQL.

### M2 = ✅ RESOLVED

`digest()` is in schema `extensions`; calls must be qualified as `extensions.digest(...)`.
No extension enabled, no `search_path` change.

### N1 = ✅ RESOLVED

B2 used `lower(btrim(email))` on both sides. The false-positive concern is retired.

## 8. What this means for the mapping

The identity picture is now complete on both sides:

| | Supabase | Production PostgreSQL |
|---|---|---|
| accounts | 3 (2 privileged) | 198 (1 admin) |
| normalized-email collisions | 0 | 0 |
| historical author | **S2** (`admin` / `approved`) | **no matching row** |

S2 — the account that wrote every `courses` and `news` row — **has no counterpart in
production** (`match_count = 0`, established in `B2_PRODUCTION_FINAL_VERIFICATION.md`). With
collisions ruled out on both sides, that is a definitive absence, not an ambiguity.

This is blocker **M4** in the design document, and it is an owner decision. No account was
created, no fallback was chosen, and no mapping was written.

## 9. Safety confirmation

- [x] Live Supabase MCP verified `connected` + authenticated + `read_only=true` before any query
- [x] Three `SELECT` statements only — no INSERT / UPDATE / DELETE / DDL / CREATE / ALTER / DROP
- [x] Read-only was **not** probed with a write statement
- [x] No `CREATE EXTENSION`, no `search_path` change
- [x] No Supabase write, no production write, no Migration, no Apply Migration 005 / 006, no Data Migration, no Create User, no Create Mapping, no Deploy, no Commit, no Push
- [x] No file in `D:\workspace\LastProject` was modified
- [x] No real email, no UUID, no full SHA-256, no token, no key appears above — hashes are
      shown only as 12-character prefixes, and full values were compared inside SQL and never returned
