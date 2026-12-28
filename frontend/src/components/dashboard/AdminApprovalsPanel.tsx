import { useCallback, useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  approveStaffAccount,
  fetchStaffRoster,
  rejectStaffAccount,
} from '../../services/staffService.ts'
import type {
  HospitalRole,
  StaffApprovalStatus,
  StaffMemberResponse,
} from '../../types/api.ts'

interface AdminApprovalsPanelProps {
  userRole: HospitalRole
  currentUserId?: string
  refreshToken: number
  onDataChanged: () => void
}

export function AdminApprovalsPanel({
  userRole,
  currentUserId,
  refreshToken,
  onDataChanged,
}: AdminApprovalsPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [filter, setFilter] = useState<'ALL' | StaffApprovalStatus>('pending')
  const [items, setItems] = useState<StaffMemberResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  const reload = useCallback((msg?: string) => {
    if (msg) setNotice(msg)
    setTick((t) => t + 1)
    onDataChanged()
  }, [onDataChanged])

  useEffect(() => {
    if (!isAdmin) return
    const controller = new AbortController()
    fetchStaffRoster(
      { approval_status: filter === 'ALL' ? undefined : filter },
      controller.signal,
    )
      .then((res) => {
        setError(null)
        setItems(res.items)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load staff approvals.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [isAdmin, filter, tick, refreshToken])

  if (!isAdmin) {
    return (
      <section className="dash-panel">
        <AlertBanner
          variant="warning"
          title="Administrator access required"
          message="You don't have permission to access this section."
        />
        <div style={{ marginTop: '0.85rem' }}>
          <Link to={ROUTES.dashboard} className="eq-card-btn eq-card-btn--primary">
            Return to Dashboard
          </Link>
        </div>
      </section>
    )
  }

  const handleDecision = async (m: StaffMemberResponse, decision: 'approve' | 'reject') => {
    setBusyId(m.id)
    setError(null)
    try {
      if (decision === 'approve') {
        await approveStaffAccount(m.id)
        reload(`Approved ${m.full_name} (${m.staff_code}) for duty eligibility.`)
      } else {
        await rejectStaffAccount(m.id)
        reload(`Rejected ${m.full_name} (${m.staff_code}).`)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Action failed.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Approvals error" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

      <section className="dash-panel">
        <header className="dash-panel-header dash-panel-header--wrap">
          <div>
            <h2 className="dash-panel-title">Staff Registration Approvals</h2>
            <p className="dash-panel-sub">
              New registrations remain Pending Approval until explicitly approved by an Administrator
            </p>
          </div>
          <div className="queue-filter-group">
            {(['pending', 'approved', 'rejected', 'ALL'] as const).map((status) => (
              <button
                key={status}
                type="button"
                className={`queue-filter-btn${filter === status ? ' queue-filter-btn--active' : ''}`}
                onClick={() => setFilter(status)}
              >
                {status === 'ALL' ? 'All' : status.charAt(0).toUpperCase() + status.slice(1)}
              </button>
            ))}
          </div>
        </header>

        {loading ? (
          <p className="queue-empty">Loading staff registration requests&hellip;</p>
        ) : items.length === 0 ? (
          <p className="queue-empty">No staff accounts found under this approval filter.</p>
        ) : (
          <div className="queue-table-wrap">
            <table className="queue-table">
              <thead>
                <tr>
                  <th>Staff ID</th>
                  <th>Full Name</th>
                  <th>Email</th>
                  <th>Requested Role</th>
                  <th>Department</th>
                  <th>Approval Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((m) => (
                  <tr key={m.id}>
                    <td className="queue-id">{m.staff_code}</td>
                    <td><strong>{m.full_name}</strong></td>
                    <td>{m.email}</td>
                    <td>{m.role_label}</td>
                    <td>{m.department ?? 'Unassigned'}</td>
                    <td>
                      <span className={`staff-pill staff-pill--${m.approval_status}`}>
                        {m.approval_label}
                      </span>
                    </td>
                    <td>
                      <div className="eq-card-actions" style={{ marginTop: 0 }}>
                        {m.approval_status !== 'approved' ? (
                          <button
                            type="button"
                            className="eq-card-btn eq-card-btn--primary"
                            disabled={busyId === m.id}
                            onClick={() => void handleDecision(m, 'approve')}
                          >
                            Approve
                          </button>
                        ) : null}
                        {m.approval_status !== 'rejected' && m.id !== currentUserId ? (
                          <button
                            type="button"
                            className="eq-card-btn"
                            disabled={busyId === m.id}
                            onClick={() => void handleDecision(m, 'reject')}
                          >
                            Reject
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
