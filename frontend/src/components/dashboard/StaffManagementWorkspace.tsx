import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import {
  CheckCircleIcon,
  ClockIcon,
  CloseIcon,
  ShieldCheckIcon,
  UserPlusIcon,
  UsersIcon,
} from '../Icons.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import { fetchDepartments } from '../../services/bedService.ts'
import {
  buildActiveResourceMaps,
  fetchResourceBundles,
} from '../../services/resourceBundleService.ts'
import {
  activateStaffAccount,
  approveStaffAccount,
  createAdminAccount,
  deactivateStaffAccount,
  fetchStaffRoster,
  rejectStaffAccount,
  updateStaffMember,
} from '../../services/staffService.ts'
import type {
  HospitalRole,
  ResourceBundleResponse,
  StaffApprovalStatus,
  StaffAvailabilityStatus,
  StaffMemberResponse,
  StaffSummaryResponse,
} from '../../types/api.ts'

interface StaffManagementWorkspaceProps {
  userRole: HospitalRole
  currentUserId?: string
  refreshToken: number
  onDataChanged: () => void
}

const ROLE_OPTIONS: { value: HospitalRole; label: string }[] = [
  { value: 'administrator', label: 'Hospital Administrator' },
  { value: 'emergency_coordinator', label: 'Emergency Coordinator' },
  { value: 'physician', label: 'Physician / Attending' },
  { value: 'triage_nurse', label: 'Triage Nurse' },
  { value: 'ambulance_dispatcher', label: 'Ambulance Dispatcher' },
  { value: 'supply_manager', label: 'Supply Manager' },
]

const AVAILABILITY_OPTIONS: { value: StaffAvailabilityStatus; label: string }[] = [
  { value: 'on_duty', label: 'On Duty' },
  { value: 'off_duty', label: 'Off Duty' },
  { value: 'on_leave', label: 'On Leave' },
  { value: 'available', label: 'Available' },
  { value: 'on_break', label: 'On Break' },
  { value: 'unavailable', label: 'Unavailable' },
]

const DEFAULT_DEPARTMENTS = [
  'Emergency Department (ED)',
  'Intensive Care Unit (ICU)',
  'Cardiac Care Unit (CCU)',
  'General Ward',
  'Unassigned',
]

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return 'S'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function StaffManagementWorkspace({
  userRole,
  currentUserId,
  refreshToken,
  onDataChanged,
}: StaffManagementWorkspaceProps) {
  const isAdmin = userRole === 'administrator'

  const [summary, setSummary] = useState<StaffSummaryResponse | null>(null)
  const [staffList, setStaffList] = useState<StaffMemberResponse[]>([])
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [departments, setDepartments] = useState<string[]>(DEFAULT_DEPARTMENTS)
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  // Filters
  const [search, setSearch] = useState('')
  const [deptFilter, setDeptFilter] = useState('ALL')
  const [roleFilter, setRoleFilter] = useState<'ALL' | HospitalRole>('ALL')
  const [availFilter, setAvailFilter] = useState<'ALL' | StaffAvailabilityStatus>('ALL')
  const [approvalFilter, setApprovalFilter] = useState<'ALL' | StaffApprovalStatus>('ALL')

  // Modals
  const [selected, setSelected] = useState<StaffMemberResponse | null>(null)
  const [editing, setEditing] = useState<StaffMemberResponse | null>(null)
  const [editRole, setEditRole] = useState<HospitalRole>('emergency_coordinator')
  const [editDept, setEditDept] = useState('')
  const [editShift, setEditShift] = useState('')
  const [editAvail, setEditAvail] = useState<StaffAvailabilityStatus>('off_duty')
  const [showCreateAdmin, setShowCreateAdmin] = useState(false)
  const [newAdminName, setNewAdminName] = useState('')
  const [newAdminEmail, setNewAdminEmail] = useState('')
  const [newAdminUser, setNewAdminUser] = useState('')
  const [newAdminPass, setNewAdminPass] = useState('')
  const [creatingAdmin, setCreatingAdmin] = useState(false)

  const reload = useCallback((msg?: string) => {
    if (msg) setNotice(msg)
    setTick((t) => t + 1)
    onDataChanged()
  }, [onDataChanged])

  const retryLoad = useCallback(() => {
    setError(null)
    setLoading(true)
    setTick((t) => t + 1)
  }, [])

  const clearFilters = () => {
    setSearch('')
    setDeptFilter('ALL')
    setRoleFilter('ALL')
    setAvailFilter('ALL')
    setApprovalFilter('ALL')
  }

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const load = async () => {
      setError(null)
      try {
        const [roster, depts, bundleRows] = await Promise.all([
          fetchStaffRoster(
            {
              department: deptFilter !== 'ALL' ? deptFilter : undefined,
              role: roleFilter !== 'ALL' ? roleFilter : undefined,
              availability: availFilter !== 'ALL' ? availFilter : undefined,
              approval_status: isAdmin && approvalFilter !== 'ALL' ? approvalFilter : undefined,
              q: search.trim() || undefined,
            },
            signal,
          ),
          fetchDepartments(signal).catch(() => []),
          fetchResourceBundles({}, signal).catch(() => []),
        ])

        if (!roster || !Array.isArray(roster.items) || !roster.summary) {
          throw new Error('Unable to load staff records right now. Please try again.')
        }

        const safeItems = roster.items
        const safeDepts = Array.isArray(depts) ? depts : []

        setSummary(roster.summary)
        setStaffList(safeItems)
        setBundles(Array.isArray(bundleRows) ? bundleRows : [])
        setDepartments(
          Array.from(
            new Set([
              ...safeDepts.map((d) => d.name),
              ...safeItems
                .map((s) => s.department)
                .filter((v): v is string => Boolean(v)),
              ...DEFAULT_DEPARTMENTS,
            ]),
          ),
        )
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setStaffList([])
        setSummary(null)
        setError(
          err instanceof ApiError
            ? err.message
            : err instanceof Error
              ? err.message
              : 'Unable to load staff records. Please try again.',
        )
      } finally {
        if (!signal.aborted) setLoading(false)
      }
    }
    void load()
    return () => controller.abort()
  }, [isAdmin, deptFilter, roleFilter, availFilter, approvalFilter, search, tick, refreshToken])

  const openEditModal = (member: StaffMemberResponse) => {
    setEditing(member)
    setEditRole(member.role)
    setEditDept(member.department ?? '')
    setEditShift(member.shift_details ?? '')
    setEditAvail(member.availability_status)
  }

  const handleAction = async (
    member: StaffMemberResponse,
    action: 'approve' | 'reject' | 'activate' | 'deactivate',
  ) => {
    const prompts: Record<typeof action, string> = {
      approve: `Approve ${member.full_name} (${member.staff_code}) for hospital duty eligibility?`,
      reject: `Reject registration for ${member.full_name} (${member.staff_code})?`,
      activate: `Reactivate account for ${member.full_name} (${member.staff_code})?`,
      deactivate: `Deactivate ${member.full_name} (${member.staff_code}) and revoke active sessions?`,
    }
    if (!window.confirm(prompts[action])) return

    setBusyId(member.id)
    setError(null)
    try {
      if (action === 'approve') {
        await approveStaffAccount(member.id)
        reload(`Approved ${member.full_name} (${member.staff_code}) for duty eligibility.`)
      } else if (action === 'reject') {
        await rejectStaffAccount(member.id)
        reload(`Rejected ${member.full_name} (${member.staff_code}).`)
      } else if (action === 'activate') {
        await activateStaffAccount(member.id)
        reload(`Activated ${member.full_name} (${member.staff_code}).`)
      } else {
        await deactivateStaffAccount(member.id)
        reload(`Deactivated ${member.full_name} (${member.staff_code}) and revoked sessions.`)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Staff action failed.')
    } finally {
      setBusyId(null)
    }
  }

  const handleInlineAvailabilityChange = async (
    member: StaffMemberResponse,
    nextStatus: StaffAvailabilityStatus,
  ) => {
    if (nextStatus === member.availability_status) return
    const nextLabel =
      AVAILABILITY_OPTIONS.find((a) => a.value === nextStatus)?.label ?? nextStatus
    if (
      !window.confirm(
        `Update availability for ${member.full_name} (${member.staff_code}) to "${nextLabel}"?`,
      )
    ) {
      return
    }
    setBusyId(member.id)
    setError(null)
    setNotice(null)
    try {
      const updated = await updateStaffMember(member.id, {
        availability_status: nextStatus,
      })
      reload(
        `Updated availability for ${updated.full_name} (${updated.staff_code}) to ${updated.availability_label}.`,
      )
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to update staff availability.',
      )
    } finally {
      setBusyId(null)
    }
  }

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault()
    if (!editing) return
    setBusyId(editing.id)
    setError(null)
    try {
      await updateStaffMember(editing.id, {
        role: isAdmin ? editRole : undefined,
        department: editDept.trim(),
        shift_details: editShift.trim(),
        availability_status: editAvail,
      })
      const code = editing.staff_code
      setEditing(null)
      reload(`Updated duty assignment for ${code}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to update staff assignment.')
    } finally {
      setBusyId(null)
    }
  }

  const handleCreateAdmin = async (e: FormEvent) => {
    e.preventDefault()
    if (creatingAdmin) return
    setCreatingAdmin(true)
    setError(null)
    try {
      const created = await createAdminAccount({
        full_name: newAdminName.trim(),
        email: newAdminEmail.trim(),
        username: newAdminUser.trim() || undefined,
        temporary_password: newAdminPass,
      })
      setShowCreateAdmin(false)
      setNewAdminName('')
      setNewAdminEmail('')
      setNewAdminUser('')
      setNewAdminPass('')
      reload(
        `Created Hospital Administrator ${created.full_name} (${created.staff_code}). Password change required on first login.`,
      )
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not create Administrator account.',
      )
    } finally {
      setCreatingAdmin(false)
    }
  }

  const bundleMaps = useMemo(() => buildActiveResourceMaps(bundles), [bundles])

  const hasActiveFilters = useMemo(
    () =>
      Boolean(search.trim()) ||
      deptFilter !== 'ALL' ||
      roleFilter !== 'ALL' ||
      availFilter !== 'ALL' ||
      approvalFilter !== 'ALL',
    [search, deptFilter, roleFilter, availFilter, approvalFilter],
  )

  return (
    <div className="dash-module-view">
      {error ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
          <AlertBanner variant="error" title="Could not load staff records" message={error} />
          <div>
            <button
              type="button"
              className="queue-filter-btn queue-filter-btn--active"
              onClick={retryLoad}
            >
              Retry
            </button>
          </div>
        </div>
      ) : null}

      {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

      {!isAdmin ? (
        <div
          className="staff-admin-notice"
          role="status"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '0.75rem',
          }}
        >
          <span>
            <strong>View-Only Staff Directory.</strong> You are viewing approved and active
            staff for coordination. Approvals, roles, and account changes require a Hospital Administrator.
          </span>
          <Link to={ROUTES.dashboard} className="staff-act-btn staff-act-btn--approve">
            Return to Dashboard
          </Link>
        </div>
      ) : null}

      {/* B. Compact Staff Summary Cards */}
      <section className="dash-panel" aria-labelledby="staff-overview-title">
        <header className="ent-section-head">
          <div>
            <h2 id="staff-overview-title" className="ent-section-title">
              Staff Management Summary
            </h2>
            <p className="ent-section-sub">
              Manage hospital staff, roles, departments, account approvals, and duty availability.
            </p>
          </div>
          <div className="ent-actions-row">
            {isAdmin ? (
              <button
                type="button"
                className="staff-act-btn staff-act-btn--approve"
                onClick={() => setShowCreateAdmin(true)}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', padding: '0.45rem 0.85rem' }}
              >
                <UserPlusIcon size={15} />
                Create Admin Account
              </button>
            ) : null}
            <button
              type="button"
              className="staff-act-btn"
              disabled={loading}
              onClick={retryLoad}
              style={{ padding: '0.45rem 0.85rem' }}
            >
              {loading ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>
        </header>

        <div className="ent-kpi-grid ent-kpi-grid--6">
          <article className="ent-stat-card ent-stat-card--blue">
            <div className="ent-stat-top">
              <span className="ent-stat-label">Total Staff</span>
              <span className="ent-stat-icon ent-stat-icon--blue" aria-hidden="true">
                <UsersIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.total_registered ?? 0}</strong>
          </article>

          <article className="ent-stat-card ent-stat-card--green">
            <div className="ent-stat-top">
              <span className="ent-stat-label">Approved Staff</span>
              <span className="ent-stat-icon ent-stat-icon--green" aria-hidden="true">
                <CheckCircleIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.approved_count ?? 0}</strong>
          </article>

          <article className="ent-stat-card ent-stat-card--amber">
            <div className="ent-stat-top">
              <span className="ent-stat-label">Pending Approvals</span>
              <span className="ent-stat-icon ent-stat-icon--amber" aria-hidden="true">
                <ClockIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.pending_count ?? 0}</strong>
          </article>

          <article className="ent-stat-card ent-stat-card--green">
            <div className="ent-stat-top">
              <span className="ent-stat-label">On Duty</span>
              <span className="ent-stat-icon ent-stat-icon--green" aria-hidden="true">
                <ShieldCheckIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.on_duty_count ?? 0}</strong>
          </article>

          <article className="ent-stat-card ent-stat-card--slate">
            <div className="ent-stat-top">
              <span className="ent-stat-label">Off Duty</span>
              <span className="ent-stat-icon ent-stat-icon--slate" aria-hidden="true">
                <ClockIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.off_duty_count ?? 0}</strong>
          </article>

          <article className="ent-stat-card ent-stat-card--amber">
            <div className="ent-stat-top">
              <span className="ent-stat-label">On Leave</span>
              <span className="ent-stat-icon ent-stat-icon--amber" aria-hidden="true">
                <ClockIcon size={17} />
              </span>
            </div>
            <strong className="ent-stat-value">{summary?.on_leave_count ?? 0}</strong>
          </article>
        </div>
      </section>

      {/* C & D. Filter Toolbar + Polished Staff Directory Table */}
      <section className="dash-panel" aria-labelledby="staff-roster-title">
        <header className="ent-section-head" style={{ marginBottom: '0.85rem' }}>
          <div>
            <h2 id="staff-roster-title" className="ent-section-title">
              Staff Directory
            </h2>
            <p className="ent-section-sub">
              Showing {staffList.length} staff member(s) &middot; Account Status and Duty Availability are tracked separately
            </p>
          </div>
        </header>

        <div className="staff-filter-bar">
          <input
            className="form-input"
            placeholder="Search Staff ID, name, or email..."
            aria-label="Search staff"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            className="form-select"
            aria-label="Filter by department"
            value={deptFilter}
            onChange={(e) => setDeptFilter(e.target.value)}
          >
            <option value="ALL">All Departments</option>
            {departments.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          <select
            className="form-select"
            aria-label="Filter by hospital role"
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value as 'ALL' | HospitalRole)}
          >
            <option value="ALL">All Roles</option>
            {ROLE_OPTIONS.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
          <select
            className="form-select"
            aria-label="Filter by availability status"
            value={availFilter}
            onChange={(e) => setAvailFilter(e.target.value as 'ALL' | StaffAvailabilityStatus)}
          >
            <option value="ALL">All Availability</option>
            {AVAILABILITY_OPTIONS.map((a) => (
              <option key={a.value} value={a.value}>
                {a.label}
              </option>
            ))}
          </select>
          <select
            className="form-select"
            aria-label="Filter by account status"
            value={approvalFilter}
            disabled={!isAdmin}
            onChange={(e) => setApprovalFilter(e.target.value as 'ALL' | StaffApprovalStatus)}
          >
            <option value="ALL">All Account Status</option>
            <option value="approved">Approved</option>
            <option value="pending">Pending Approval</option>
            <option value="rejected">Rejected</option>
          </select>
          <button
            type="button"
            className="staff-clear-btn"
            disabled={!hasActiveFilters}
            onClick={clearFilters}
          >
            Clear Filters
          </button>
        </div>

        {loading ? (
          <p className="queue-empty" aria-live="polite">
            Loading staff directory&hellip;
          </p>
        ) : staffList.length === 0 ? (
          <div className="eq-empty-state">
            <div className="eq-empty-title">No Staff Records Found</div>
            <p className="eq-empty-sub">
              {error
                ? 'Unable to display staff records due to an error. Click Retry above.'
                : 'No registered staff members match your current search or filter criteria.'}
            </p>
          </div>
        ) : (
          <div className="queue-table-wrap">
            <table className="queue-table">
              <thead>
                <tr>
                  <th>Staff ID</th>
                  <th>Staff Details</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Department</th>
                  <th>Availability</th>
                  <th>Account Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {staffList.map((m) => {
                  const isSelf = currentUserId !== undefined && m.id === currentUserId
                  const busy = busyId === m.id
                  const reservedBundle = bundleMaps.byStaffId.get(m.id)
                  return (
                    <tr key={m.id}>
                      <td>
                        <span className="eq-device-code">{m.staff_code}</span>
                      </td>
                      <td>
                        <div className="staff-profile-cell">
                          <span className="staff-avatar-chip" aria-hidden="true">
                            {getInitials(m.full_name)}
                          </span>
                          <div className="staff-profile-meta">
                            <span className="staff-profile-name">{m.full_name}</span>
                            <span className="staff-profile-sub">
                              @{m.username}
                              {m.shift_details ? ` · ${m.shift_details}` : ''}
                            </span>
                          </div>
                        </div>
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>{m.email}</td>
                      <td style={{ whiteSpace: 'nowrap' }}>{m.role_label}</td>
                      <td>{m.department ?? 'Unassigned'}</td>
                      <td>
                        {reservedBundle ? (
                          <div>
                            <span
                              className={`staff-bundle-badge staff-bundle-badge--${reservedBundle.status}`}
                            >
                              {reservedBundle.status === 'confirmed'
                                ? `Assigned (${reservedBundle.bundle_code})`
                                : `Reserved (${reservedBundle.bundle_code})`}
                            </span>
                            <div className="eq-device-meta">Base: {m.availability_label}</div>
                          </div>
                        ) : isAdmin ? (
                          <select
                            className={`staff-avail-select staff-avail-select--${m.availability_status}`}
                            aria-label={`Availability for ${m.full_name}`}
                            value={m.availability_status}
                            disabled={busy}
                            onChange={(e) =>
                              void handleInlineAvailabilityChange(
                                m,
                                e.target.value as StaffAvailabilityStatus,
                              )
                            }
                          >
                            {AVAILABILITY_OPTIONS.map((a) => (
                              <option
                                key={a.value}
                                value={a.value}
                                disabled={
                                  !m.eligible_for_duty &&
                                  (a.value === 'on_duty' || a.value === 'available')
                                }
                              >
                                {a.label}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <span className={`staff-pill staff-pill--${m.availability_status}`}>
                            {m.availability_label}
                          </span>
                        )}
                      </td>
                      <td>
                        <div className="staff-status-stack">
                          <span className={`staff-pill staff-pill--${m.approval_status}`}>
                            {m.approval_label}
                          </span>
                          <span
                            className={`staff-pill staff-pill--${m.is_active ? 'approved' : 'inactive'}`}
                          >
                            {m.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </div>
                      </td>
                      <td>
                        <div className="staff-actions-group">
                          <button
                            type="button"
                            className="staff-act-btn"
                            onClick={() => setSelected(m)}
                          >
                            Details
                          </button>
                          {isAdmin ? (
                            <>
                              <button
                                type="button"
                                className="staff-act-btn"
                                disabled={busy}
                                onClick={() => openEditModal(m)}
                              >
                                Duty
                              </button>
                              {m.approval_status !== 'approved' ? (
                                <button
                                  type="button"
                                  className="staff-act-btn staff-act-btn--approve"
                                  disabled={busy}
                                  onClick={() => void handleAction(m, 'approve')}
                                >
                                  Approve
                                </button>
                              ) : null}
                              {m.approval_status !== 'rejected' && !isSelf ? (
                                <button
                                  type="button"
                                  className="staff-act-btn staff-act-btn--danger"
                                  disabled={busy}
                                  onClick={() => void handleAction(m, 'reject')}
                                >
                                  Reject
                                </button>
                              ) : null}
                              {m.is_active && !isSelf ? (
                                <button
                                  type="button"
                                  className="staff-act-btn staff-act-btn--danger"
                                  disabled={busy}
                                  onClick={() => void handleAction(m, 'deactivate')}
                                >
                                  Deactivate
                                </button>
                              ) : !m.is_active ? (
                                <button
                                  type="button"
                                  className="staff-act-btn staff-act-btn--approve"
                                  disabled={busy}
                                  onClick={() => void handleAction(m, 'activate')}
                                >
                                  Activate
                                </button>
                              ) : null}
                            </>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Staff Details Modal */}
      {selected ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setSelected(null)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h3 className="detail-modal-title">{selected.full_name}</h3>
                <p className="detail-modal-code">
                  {selected.staff_code} &middot; @{selected.username}
                </p>
              </div>
              <button
                type="button"
                className="detail-modal-close"
                onClick={() => setSelected(null)}
                aria-label="Close"
              >
                <CloseIcon size={18} />
              </button>
            </header>
            <div className="detail-modal-body">
              <dl className="detail-grid">
                <div>
                  <dt>Email</dt>
                  <dd>{selected.email}</dd>
                </div>
                <div>
                  <dt>Hospital Role</dt>
                  <dd>{selected.role_label}</dd>
                </div>
                <div>
                  <dt>Department</dt>
                  <dd>{selected.department ?? 'Unassigned'}</dd>
                </div>
                <div>
                  <dt>Availability</dt>
                  <dd>{selected.availability_label}</dd>
                </div>
                <div>
                  <dt>Shift Details</dt>
                  <dd>{selected.shift_details ?? 'Not assigned'}</dd>
                </div>
                <div>
                  <dt>Account Status</dt>
                  <dd>
                    {selected.approval_label} &middot; {selected.is_active ? 'Active' : 'Inactive'}
                  </dd>
                </div>
                <div>
                  <dt>Duty Eligible</dt>
                  <dd>{selected.eligible_for_duty ? 'Yes' : 'No'}</dd>
                </div>
                <div>
                  <dt>Registered At</dt>
                  <dd>{fmtDate(selected.created_at)}</dd>
                </div>
              </dl>
            </div>
            <div className="detail-modal-footer">
              <button type="button" className="queue-refresh-btn" onClick={() => setSelected(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Duty Assignment Edit Modal */}
      {editing ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setEditing(null)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h3 className="detail-modal-title">Duty Assignment &mdash; {editing.full_name}</h3>
                <p className="detail-modal-code">
                  {editing.staff_code} &middot; {editing.role_label}
                </p>
              </div>
              <button
                type="button"
                className="detail-modal-close"
                onClick={() => setEditing(null)}
                aria-label="Close"
              >
                <CloseIcon size={18} />
              </button>
            </header>
            <form className="detail-modal-body" onSubmit={handleSaveEdit}>
              {!editing.eligible_for_duty ? (
                <AlertBanner
                  variant="warning"
                  title="Not eligible for duty"
                  message="Only Approved and Active staff can be set to On Duty or Available."
                />
              ) : null}
              <div className="form-field">
                <label className="form-label">Hospital Role</label>
                <select
                  className="form-select"
                  value={editRole}
                  disabled={currentUserId === editing.id}
                  onChange={(e) => setEditRole(e.target.value as HospitalRole)}
                >
                  {ROLE_OPTIONS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </select>
                {currentUserId === editing.id ? (
                  <p className="form-hint">You cannot remove your own Administrator role.</p>
                ) : null}
              </div>
              <div className="form-field">
                <label className="form-label">Department</label>
                <input
                  className="form-input"
                  list="staff-dept-list"
                  placeholder="e.g. Emergency Department (ED)"
                  value={editDept}
                  onChange={(e) => setEditDept(e.target.value)}
                />
                <datalist id="staff-dept-list">
                  {departments
                    .filter((d) => d !== 'Unassigned')
                    .map((d) => (
                      <option key={d} value={d} />
                    ))}
                </datalist>
              </div>
              <div className="form-field">
                <label className="form-label">Availability Status</label>
                <select
                  className="form-select"
                  value={editAvail}
                  onChange={(e) => setEditAvail(e.target.value as StaffAvailabilityStatus)}
                >
                  {AVAILABILITY_OPTIONS.map((a) => (
                    <option
                      key={a.value}
                      value={a.value}
                      disabled={
                        !editing.eligible_for_duty &&
                        (a.value === 'on_duty' || a.value === 'available')
                      }
                    >
                      {a.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label className="form-label">Shift Details</label>
                <input
                  className="form-input"
                  placeholder="e.g. Day Shift (07:00 – 15:00)"
                  value={editShift}
                  onChange={(e) => setEditShift(e.target.value)}
                />
              </div>
              <div className="detail-modal-footer">
                <button type="button" className="queue-refresh-btn" onClick={() => setEditing(null)}>
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn-primary bed-action-btn"
                  disabled={busyId === editing.id}
                >
                  {busyId === editing.id ? 'Saving...' : 'Save Assignment'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Create Additional Admin Modal (Admin only) */}
      {showCreateAdmin ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setShowCreateAdmin(false)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h3 className="detail-modal-title">Create Administrator Account</h3>
                <p className="detail-modal-code">
                  New administrator must change temporary password on first login
                </p>
              </div>
              <button
                type="button"
                className="detail-modal-close"
                onClick={() => setShowCreateAdmin(false)}
                aria-label="Close"
              >
                <CloseIcon size={18} />
              </button>
            </header>
            <form className="detail-modal-body" onSubmit={handleCreateAdmin}>
              <div className="form-field">
                <label className="form-label">Full Name</label>
                <input
                  className="form-input"
                  value={newAdminName}
                  onChange={(e) => setNewAdminName(e.target.value)}
                  required
                />
              </div>
              <div className="form-field">
                <label className="form-label">Email Address</label>
                <input
                  type="email"
                  className="form-input"
                  value={newAdminEmail}
                  onChange={(e) => setNewAdminEmail(e.target.value)}
                  required
                />
              </div>
              <div className="form-field">
                <label className="form-label">Username (Optional)</label>
                <input
                  className="form-input"
                  value={newAdminUser}
                  onChange={(e) => setNewAdminUser(e.target.value)}
                />
              </div>
              <div className="form-field">
                <label className="form-label">Temporary Password (min 12 chars)</label>
                <input
                  type="password"
                  className="form-input"
                  value={newAdminPass}
                  onChange={(e) => setNewAdminPass(e.target.value)}
                  required
                  minLength={12}
                />
              </div>
              <div className="detail-modal-footer">
                <button
                  type="button"
                  className="queue-refresh-btn"
                  onClick={() => setShowCreateAdmin(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn-primary bed-action-btn"
                  disabled={creatingAdmin}
                >
                  {creatingAdmin ? 'Creating...' : 'Create Administrator'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  )
}
