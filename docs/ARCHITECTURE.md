# MedCoord Architecture & Workflow Design

## 1. System Architecture

```mermaid
flowchart LR
  UI["React + TypeScript SPA (Vite)"] -->|"REST API (HttpOnly Cookie)"| API["FastAPI Backend (/api/v1)"]
  UI <-->|"SSE Stream (/api/v1/events/stream)"| HUB["RealTimeEventHub (Bounded Queues)"]
  API --> SVC["Domain Services (Patient, Bundle, Transfer, Bed, Equipment, Staff)"]
  SVC --> DB[("PostgreSQL 18")]
  SVC -->|"Same Transaction"| OB["outbox_events Table"]
  WRK["OutboxWorker (SKIP LOCKED)"] -->|"Poll / Claim / Backoff"| OB
  WRK -->|"At-least-once publish"| HUB
  API -->|"Snapshot Recovery"| DB
```

---

## 2. Database Entity-Relationship Diagram (Core Operational Schema)

```mermaid
erDiagram
  USERS ||--o{ AUTH_SESSIONS : holds
  USERS ||--o{ ENCOUNTERS : registers
  DEPARTMENTS ||--o{ BEDS : contains
  DEPARTMENTS ||--o{ EQUIPMENT_DEVICES : owns
  PATIENTS ||--o{ ENCOUNTERS : has
  PATIENTS ||--o{ PATIENT_DOCUMENTS : attaches
  ENCOUNTERS ||--o{ BED_WAITING_LIST_ENTRIES : queues
  ENCOUNTERS ||--o{ PRIORITY_CHANGE_RECORDS : audits
  ENCOUNTERS ||--o{ RESOURCE_BUNDLES : requests
  ENCOUNTERS ||--o{ PATIENT_TRANSFERS : tracks
  RESOURCE_BUNDLES ||--o{ RESOURCE_BUNDLE_ITEMS : locks
  BEDS ||--o{ BED_HOLDS : reserves
  BEDS ||--o{ BED_ALLOCATION_HISTORY : logs
  EQUIPMENT_DEVICES ||--o{ EQUIPMENT_ASSIGNMENTS : assigns
  EQUIPMENT_DEVICES ||--o{ EQUIPMENT_MAINTENANCE_RECORDS : maintains
```

Additional durable governance/messaging tables:
- `outbox_events` (unique `event_id`, `delivery_status`, `attempt_count`, `next_retry_at`, `locked_by`, `locked_at`)
- `processed_events` (unique `(event_id, consumer_name)`)
- `supervisor_override_audits`
- `operational_activity`
- `role_permissions`

---

## 3. Authentication & RBAC

- Passwords hashed securely; session tokens stored hashed in `auth_sessions` and delivered as `HttpOnly`, `SameSite=Lax` cookies (`Bearer` header also supported).
- Public self-registration allows only the 5 operational staff roles (`emergency_coordinator`, `physician`, `triage_nurse`, `ambulance_dispatcher`, `supply_manager`); `administrator` and `patient` are blocked.
- Non-admin/non-coordinator staff are department-scoped across encounter reads, documents, resource bundles, atomic transfers, SSE events, and authoritative snapshots (`MED-10`).
- Supervisor bed overrides (`POST /api/v1/beds/{id}/override`) are strictly `ADMINISTRATOR`-only and refuse occupied/held beds with HTTP `409` while auditing every attempt (`MED-11`).

---

## 4. Atomic Resource Bundle Allocation Workflow (`MED-03`, `MED-04`, `MED-05`)

1. Caller submits `POST /api/v1/resource-bundles/hold` with `encounter_id`, `require_bed`, `bed_category`, `equipment_categories`, `staff_role`, and `hold_minutes`.
2. Overdue holds are swept inline using the injectable `Clock` (`app.core.clock.get_clock()`).
3. Canonical deadlock-free `SELECT ... FOR UPDATE` lock order (single-table queries, zero outer joins):
   1. `Encounter`
   2. `Bed` ordered by `(bed_code ASC, id ASC)`
   3. `EquipmentDevice` (strictly within the encounter's department, case-insensitive) ordered by `(equipment_code ASC, id ASC)`
   4. `User` qualified staff (approved, active, `ON_DUTY` / `AVAILABLE`, same department) ordered by `(staff_code ASC, id ASC)`
4. If **any** resource is unavailable: full rollback, patient placed on `BedWaitingListEntry` (`AWAITING_BED`), `waiting_list.added` outbox event emitted, HTTP `409` returned.
5. Otherwise: bed → `HELD`, equipment → `RESERVED`, staff locked via `resource_bundle_items.is_active = True` (enforced globally by partial unique index **`uq_active_resource_reservation`**), `bundle.held` outbox event emitted, single `db.commit()`.
6. On `POST /confirm`: checks `now >= expires_at` inline; stale confirmation marks `EXPIRED`, releases all 3 resources, emits `bundle.expired`, commits, and returns HTTP `409`. Valid confirmation sets bed → `OCCUPIED`, equipment → `IN_USE`, bundle → `CONFIRMED`, and emits `bundle.confirmed` + `bed.assigned`.

---

## 5. Atomic Inter-Department Transfer Workflow (`MED-06`, `MED-07`)

1. Caller submits `POST /api/v1/transfers/execute` with `encounter_id`, `destination_department`, `reason`, and optional destination resource overrides (inheriting active source bundle requirements when omitted).
2. Deadlock-free canonical lock order:
   1. `Encounter`
   2. Active source `ResourceBundle`
   3. Union of source bed + destination candidate beds ordered by `(bed_code ASC, id ASC)`
   4. Union of source equipment + destination department equipment ordered by `(equipment_code ASC, id ASC)`
   5. Union of source staff + destination department staff ordered by `(staff_code ASC, id ASC)`
3. **Failure (`MED-06`):** If any destination resource is missing (or encounter already moved), `db.rollback()` preserves the source assignment untouched. A clean audit transaction persists `PatientTransfer(status=FAILED)`, `BedAllocationHistory(action="transfer_failed")`, `OperationalActivity`, and `transfer.failed` outbox event, returning HTTP `409`.
4. **Success (`MED-07`):** Inside ONE transaction, releases source bundle/bed/equipment/staff, creates `CONFIRMED` destination bundle, occupies destination bed & equipment, updates `Encounter` (`department`, `assigned_bed_id`, `version + 1`), syncs department bed counts, persists `PatientTransfer(status=COMPLETED)` + audit + `transfer.completed` outbox event, and executes a single `db.commit()`.

---

## 6. Real-Time SSE & Transactional Outbox (`MED-09`, `MED-12`)

- **Why SSE:** MedCoord real-time updates are server → client only; SSE works natively with HttpOnly cookies, supports automatic reconnection + `Last-Event-ID` replay, and requires zero extra libraries.
- **Transactional Outbox:** Business services call `enqueue_outbox_event(db, ...)` inside the **same** transaction as the state mutation — never publishing before commit.
- **Worker Delivery:** `OutboxWorker` polls every `1.0s`, claims rows via PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`, reclaims stale `processing` leases after `60s`, retries transient failures with bounded exponential backoff (`min(2 ** attempt, 300)` s), and records `FAILED` after `max_attempts = 5`.
- **Delivery Semantics:** Transport is **at-least-once**. Duplicate business effects are prevented by `processed_events` (`UNIQUE (event_id, consumer_name)`).
- **Snapshot Recovery:** Reconnecting clients invoke `GET /api/v1/events/snapshot` (and replay via `Last-Event-ID`) to recover missed state directly from PostgreSQL. Bounded per-client queues (`maxsize=100`) emit `resync.required` on overflow.

---

## 7. Controlled Fault Injection (Test-Only)

Located at `backend/app/core/fault_injection.py`:
- Supported hooks: `db_transaction_failure`, `destination_allocation_failure`, `outbox_delivery_failure`, `worker_crash`, `client_disconnect`, `event_replay_recovery`.
- Strictly prohibited when `APP_ENV` is `production` or `prod` (calling `arm()` raises `RuntimeError`, and `maybe_trigger()` is a no-op).
- Disabled by default; used via `with inject_fault("outbox_delivery_failure"):` inside automated tests.
