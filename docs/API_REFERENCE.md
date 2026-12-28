# MedCoord API Reference (`/api/v1`)

All endpoints except `/api/health`, `/api/v1/auth/login`, and `/api/v1/auth/register` require a valid backend session (`medcoord_session` HttpOnly cookie or `Authorization: Bearer` token).

## System & Health
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Application & PostgreSQL connectivity check |
| `GET` | `/api/v1/` | Public | API version metadata |

## Authentication
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Public | Staff self-registration (5 staff roles only; never Admin/Patient) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate against PostgreSQL and create session |
| `POST` | `/api/v1/auth/logout` | Authenticated | Revoke session and clear cookie |
| `GET` | `/api/v1/auth/me` | Authenticated | Current user profile |
| `PATCH` | `/api/v1/auth/me` | Authenticated | Update own profile (cannot change role) |
| `POST` | `/api/v1/auth/change-password` | Authenticated | Change password & clear `must_change_password` |

## Patients, Encounters & Documents
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/encounters` | Coordinator, Physician, Triage Nurse, Admin | Register patient + encounter (`encounter.registered` outbox event) |
| `GET` | `/api/v1/encounters` | All staff (dept-scoped) | Priority-ordered queue (`priority_rank, arrived_at, encounter_code, id`) |
| `GET` | `/api/v1/encounters/recent` | All staff (dept-scoped) | Paginated recently registered patients |
| `GET` | `/api/v1/encounters/{encounter_id}` | All staff (dept-scoped) | Single encounter detail including `version` |
| `PATCH` | `/api/v1/encounters/{encounter_id}` | Intake/Allocation roles (dept-scoped) | Versioned update (`MED-08`, returns `409` on stale version) + priority audit (`MED-01`) |
| `GET` | `/api/v1/patients` | All staff (dept-scoped) | Patient directory |
| `POST` | `/api/v1/encounters/{encounter_id}/documents` | Coordinator, Physician, Triage Nurse, Admin | Secure private medical document upload |
| `GET` | `/api/v1/encounters/{encounter_id}/documents` | Authorized roles (dept-scoped) | List documents for encounter |
| `GET` | `/api/v1/patients/{patient_id}/documents` | Authorized roles (dept-scoped) | List documents for patient |
| `GET` | `/api/v1/documents/{document_id}/download` | Authorized roles (dept-scoped) | Stream private file with audit log |

## Bed Management & Supervisor Override
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/departments` | All staff | Departments with live bed occupancy |
| `POST` / `PATCH` | `/api/v1/departments` / `/{dept_id}` | Admin, Coordinator | Create/update departments |
| `GET` | `/api/v1/beds/summary` | All staff | Aggregate bed status counts |
| `GET` | `/api/v1/beds/inventory` | All staff | Physical bed inventory (`department`, `status` filters) |
| `POST` | `/api/v1/beds/inventory` | Admin, Coordinator | Register physical bed |
| `PATCH` | `/api/v1/beds/{bed_id}/status` | Allocation roles | Toggle maintenance / available |
| `PATCH` / `DELETE` | `/api/v1/beds/{bed_id}` | Admin, Coordinator | Edit metadata / safe-delete unoccupied bed |
| `POST` | `/api/v1/beds/{bed_id}/override` | **Administrator only** | Mandatory-reason override (`MED-11`; blocks occupied/held with `409`) |
| `GET` | `/api/v1/beds/waiting-list` | All staff | Deterministic priority-ordered waiting list |
| `GET` | `/api/v1/beds/history` | All staff | Bed allocation audit history |
| `POST` | `/api/v1/encounters/{id}/bed-request` | Allocation roles | Check compatible bed availability |
| `POST` | `/api/v1/encounters/{id}/bed-not-required` | Allocation roles | Mark encounter as not requiring a bed |
| `POST` | `/api/v1/encounters/{id}/bed-hold` | Allocation roles | Standalone temporary bed hold |
| `POST` | `/api/v1/bed-holds/{hold_id}/confirm` | Allocation roles | Confirm standalone hold |
| `POST` | `/api/v1/beds/{bed_id}/release` | Allocation roles | Release held/occupied bed |
| `POST` | `/api/v1/encounters/{id}/discharge` | Allocation roles | Discharge patient with cleaning check |
| `POST` | `/api/v1/encounters/{id}/transfer` | Allocation roles | Standalone bed transfer |

## Atomic Resource Bundles (`MED-03`, `MED-04`, `MED-05`)
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/resource-bundles/hold` | Allocation roles (dept-scoped) | Atomic dept-safe hold of bed + equipment + qualified staff (`201` / `409`) |
| `GET` | `/api/v1/resource-bundles` | All staff (dept-scoped) | List bundles (`encounter_id`, `status` filters) |
| `GET` | `/api/v1/resource-bundles/{bundle_id}` | All staff (dept-scoped) | Bundle detail (sweeps overdue holds first) |
| `POST` | `/api/v1/resource-bundles/{bundle_id}/confirm` | Allocation roles | Confirm active hold (`409` if expired, releases resources) |
| `POST` | `/api/v1/resource-bundles/{bundle_id}/cancel` | Allocation roles | Cancel active hold & release resources |
| `POST` | `/api/v1/resource-bundles/expire-overdue` | Allocation roles | Explicitly expire overdue holds via active clock |

## Atomic Patient Transfers (`MED-06`, `MED-07`)
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/transfers/execute` | Allocation roles (dept-scoped) | Atomic swap (`201 COMPLETED` or `409 FAILED` preserving source) |
| `GET` | `/api/v1/transfers/history` | All staff (dept-scoped) | Transfer audit history (`status`, `encounter_id`, `department`) |
| `GET` | `/api/v1/transfers/{transfer_id}` | All staff (dept-scoped) | Single transfer detail incl. assigned/released resources & failure reason |
| `GET` / `POST` / `PATCH` | `/api/v1/transfers` / `/{transfer_id}` | Staff / Transfer ops | Legacy dispatch transfer queue |

## Real-Time Events & Outbox (`MED-09`, `MED-12`)
| Method | Path | Access | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/events/stream` | All staff (dept-scoped, blocks Patient) | Authenticated SSE stream with `Last-Event-ID` replay & 15s keepalive |
| `GET` | `/api/v1/events/snapshot` | All staff (dept-scoped) | Authoritative PostgreSQL snapshot for reconnect recovery |
| `GET` | `/api/v1/events/outbox/stats` | **Administrator only** | Aggregate outbox delivery & processed marker counts |

## Equipment, Staff, Admin, Search & Assistant
- **Equipment (`/api/v1/equipment/*`):** summary, categories, devices CRUD, assignments, return/inspect, maintenance logs, consumables, alerts, history, gallery availability, and staff equipment requests/approval workflow.
- **Staff (`/api/v1/staff/*`):** roster listing, approval/rejection, activate/deactivate, role/department/shift/availability updates (`on_duty`, `off_duty`, `on_leave`, `available`, `on_break`, `unavailable`), additional Admin creation.
- **Admin (`/api/v1/admin/*`):** `/overview`, `/roles`, `/roles/{role}`, `/reports`, `/reports/export` (CSV).
- **Dashboard & Search:** `/api/v1/dashboard/summary`, `/api/v1/beds`, `/api/v1/equipment`, `/api/v1/staff`, `/api/v1/cases`, `/api/v1/activity`, `/api/v1/search`.
- **AI Doctor Assistant:** `/api/v1/assistant/chat`, `/status`, `/suggestions`.
