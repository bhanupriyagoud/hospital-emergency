# MedCoord Acceptance Test & Load Test Report

**Environment:** Windows PowerShell 5.1, Python 3.14.3, PostgreSQL 18, Node.js v23.11.1, Vite 8.4.5.
**Database head:** `0015_transactional_outbox`.

---

## 1. Mandatory Acceptance Test Matrix (`MED-01` – `MED-12`)

| ID | Requirement | Verification Scope | Status |
| --- | --- | --- | --- |
| **MED-01** | Deterministic priority sorting (`P1` → `P4`) + audited priority changes | `tests/test_med_group1.py` | **PASS** |
| **MED-02** | Deterministic tie-breaking `(priority_rank, arrived_at, encounter_code, id)` | `tests/test_med_group1.py` | **PASS** |
| **MED-03** | Atomic dept-safe resource-bundle matching (lowest IDs, zero partial holds) | `tests/test_med_phase2.py` | **PASS** |
| **MED-04** | 20 simultaneous clients racing for 1 bundle (`1×201`, `19×409`) | `tests/test_med_04_pg_concurrency.py` (**Live PG 18**) | **PASS** |
| **MED-05** | Injectable `Clock` hold expiry & stale confirm rejection (`HTTP 409`) | `tests/test_med_phase2.py` | **PASS** |
| **MED-06** | Failed transfer preserves complete source assignment & logs `FAILED` | `tests/test_med_phase3.py` | **PASS** |
| **MED-07** | Successful atomic transfer + mid-transaction rollback test + PG races | `tests/test_med_phase3.py` + `tests/test_med_06_07_pg_concurrency.py` (**Live PG 18**) | **PASS** |
| **MED-08** | Optimistic concurrency (`version`), stale `PATCH` → `HTTP 409` | `tests/test_med_group1.py` + `tests/test_med_08_pg_concurrency.py` (**Live PG 18**) | **PASS** |
| **MED-09** | SSE real-time stream, dept scoping, queue overflow, replay & snapshot | `tests/test_med_phase4.py` + `tests/test_med_09_12_pg_concurrency.py` (**Live PG 18**) | **PASS** |
| **MED-10** | Department-scoped authorization blocks cross-department reads | `tests/test_med_group1.py` + `test_med_phase3.py` + `test_med_phase4.py` | **PASS** |
| **MED-11** | Supervisor-only bed override blocks occupied/held beds & audits | `tests/test_med_group1.py` | **PASS** |
| **MED-12** | Transactional outbox, retry/backoff, idempotency, crash recovery & 4-worker `SKIP LOCKED` | `tests/test_med_phase4.py` + `tests/test_med_09_12_pg_concurrency.py` (**Live PG 18**) | **PASS** |

---

## 2. Live Load Test Report (`backend/scripts/load_test.py`)

**Workload:** `50` concurrent clients, `1,000` mixed authenticated requests against live FastAPI + PostgreSQL 18 (`30% GET /dashboard/summary`, `25% GET /encounters`, `20% GET /beds/waiting-list`, `15% GET /events/snapshot`, `10% PATCH /encounters/{id}` with preceding version `GET`). All `LDT_*` records cleaned up automatically after each run.

**Target:** `p95 < 750 ms` with `0` unexpected 5xx/DB errors.

| Run Configuration | Throughput | 200 OK | 409 OCC | 5xx / Net Err | Avg | p50 | p95 | p99 | Target (`<750ms`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (`--workers 1`, `DB_POOL=5/10`) | `42.90 req/s` | `967` | `33` | `0` | `820.75 ms` | `688.99 ms` | `1608.06 ms` | `2244.00 ms` | **FAIL** |
| 4 Workers (`DB_POOL=20/30`, pre-probe opt.) | `64.93 req/s` | `979` | `19` | `2` (`1×500`, `1×ReadError`) | `363.18 ms` | `229.02 ms` | `1114.35 ms` | `4001.36 ms` | **FAIL** *(pool exceeded PG default `max_connections=100`)* |
| 4 Workers (`DB_POOL=10/10` = max 80 conns, pre-probe opt.) | `62.88 req/s` | `981` | `19` | **`0`** | **`402.73 ms`** | **`315.82 ms`** | **`834.98 ms`** | `3190.17 ms` | **FAIL** *(85 ms above 750 ms target)* |

### Bottleneck Diagnosis & Optimizations Applied
- **Single-request latencies profiled:** `/dashboard/summary` `16.5–37.7 ms`, `/encounters` `18.0–24.5 ms`, `/beds/waiting-list` `10.6–32.8 ms`, `/events/snapshot` `26.4–46.3 ms`.
- **Applied:**
  1. Added lightweight read-only `LIMIT 1` pre-probes to `expire_overdue_resource_bundles()` and `expire_stale_holds()` so read endpoints avoid unnecessary `SELECT ... FOR UPDATE` locks when no holds are overdue.
  2. Tuned `backend/.env` connection pool to `DB_POOL_SIZE=10, DB_MAX_OVERFLOW=10` (safe 80 total max connections across 4 workers under PostgreSQL's default 100 limit), reducing `p95` from **`1608.06 ms` → `834.98 ms`** and `p50` from **`688.99 ms` → `315.82 ms`** with **`0` 5xx/DB errors**.
- **Remaining gap:** `p95` is `84.98 ms` above the `750 ms` target under single-host local Windows load (50 client threads + 4 Uvicorn workers + 4 `OutboxWorker` threads + PostgreSQL 18 sharing one machine), primarily due to `GET /events/snapshot` duplicating encounter/dashboard queries and `PATCH` samples issuing a sequential `GET` + `PATCH`.

---

## 3. Verification Caveats

- **Browser UI verification:** Live Chrome DevTools verification depends on Chrome running with remote debugging enabled (`DevToolsActivePort`). See the Phase 5 final report for exact execution status.
- **Deterministic reset:** `backend/scripts/reset_synthetic_data.py --dry-run` verified safe execution (protects `users`, `auth_sessions`, real patients `5`, real encounters `5`, and synthetic departments referenced by real encounters).
