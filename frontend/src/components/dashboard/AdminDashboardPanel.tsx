import { useCallback, useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import {
  ActivityIcon,
  ArrowLeftRightIcon,
  BedIcon,
  CheckCircleIcon,
  ClockIcon,
  HeartPulseIcon,
  ShieldCheckIcon,
  StethoscopeIcon,
  UsersIcon,
} from '../Icons.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import { fetchAdminOverview } from '../../services/adminService.ts'
import { fetchDepartments } from '../../services/bedService.ts'
import { fetchResourceBundles } from '../../services/resourceBundleService.ts'
import type {
  AdminOverviewResponse,
  DepartmentOccupancyDetailResponse,
  HospitalRole,
  ResourceBundleResponse,
} from '../../types/api.ts'
import { ActivityPanel } from './ActivityPanel.tsx'
import { EquipmentPanel } from './EquipmentPanel.tsx'
import { PriorityPanel } from './PriorityPanel.tsx'
import { ResourceBundlesPanel } from './ResourceBundlesPanel.tsx'

interface AdminDashboardPanelProps {
  userRole: HospitalRole
  refreshToken: number
}

export function AdminDashboardPanel({
  userRole,
  refreshToken,
}: AdminDashboardPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null)
  const [departments, setDepartments] = useState<DepartmentOccupancyDetailResponse[]>([])
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  const handleRefresh = useCallback(() => {
    setError(null)
    setLoading(true)
    setTick((t) => t + 1)
  }, [])

  useEffect(() => {
    if (!isAdmin) return
    const controller = new AbortController()
    let timedOut = false
    const timeoutId = window.setTimeout(() => {
      timedOut = true
      controller.abort()
    }, 12_000)

    Promise.all([
      fetchAdminOverview(controller.signal),
      fetchDepartments(controller.signal).catch(() => []),
      fetchResourceBundles({}, controller.signal).catch(() => []),
    ])
      .then(([data, deptRows, bundleRows]) => {
        setError(null)
        setOverview(data)
        setDepartments(Array.isArray(deptRows) ? deptRows : [])
        setBundles(Array.isArray(bundleRows) ? bundleRows : [])
      })
      .catch((err: unknown) => {
        if (timedOut) {
          setError(
            'Admin overview request timed out. Please verify the backend is running and click Retry.',
          )
          return
        }
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load Administrator overview.',
        )
      })
      .finally(() => {
        window.clearTimeout(timeoutId)
        if (!controller.signal.aborted || timedOut) {
          setLoading(false)
        }
      })
    return () => {
      window.clearTimeout(timeoutId)
      controller.abort()
    }
  }, [isAdmin, tick, refreshToken])

  if (!isAdmin) {
    return (
      <section className="dash-panel" role="status">
        <AlertBanner
          variant="warning"
          title="Administrator access required"
          message="You don't have permission to access this section. Return to your dashboard to continue."
        />
        <div style={{ marginTop: '0.85rem' }}>
          <Link to={ROUTES.dashboard} className="eq-card-btn eq-card-btn--primary">
            Return to Dashboard
          </Link>
        </div>
      </section>
    )
  }

  const occupancyPct =
    overview && overview.total_beds > 0
      ? Math.round((overview.occupied_beds / overview.total_beds) * 100)
      : 0

  return (
    <div className="dash-module-view">
      {error ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
          <AlertBanner variant="error" title="Overview load failed" message={error} />
          <div>
            <button
              type="button"
              className="queue-filter-btn queue-filter-btn--active"
              onClick={handleRefresh}
            >
              Retry
            </button>
          </div>
        </div>
      ) : null}

      {!overview && loading && !error ? (
        <section className="dash-panel" aria-live="polite">
          <p className="queue-empty">Loading hospital administration overview&hellip;</p>
        </section>
      ) : null}

      {overview ? (
        <>
          {/* B. Hospital Overview Statistics */}
          <section className="dash-panel" aria-labelledby="admin-overview-heading">
            <header className="ent-section-head">
              <div>
                <h2 id="admin-overview-heading" className="ent-section-title">
                  Hospital Overview Statistics
                </h2>
                <p className="ent-section-sub">
                  Hospital-wide operational summary sourced live from your database
                </p>
              </div>
              <div className="ent-actions-row">
                <Link to={ROUTES.adminApprovals} className="staff-act-btn staff-act-btn--approve">
                  Pending Approvals ({overview.pending_staff_approvals})
                </Link>
                <Link to={ROUTES.bedManagement} className="staff-act-btn">
                  Manage Beds
                </Link>
                <Link to={ROUTES.adminReports} className="staff-act-btn">
                  Reports
                </Link>
                <button type="button" className="staff-act-btn" onClick={handleRefresh}>
                  Refresh
                </button>
              </div>
            </header>

            <div className="ent-kpi-grid">
              <article className="ent-stat-card ent-stat-card--teal">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Total Registered Patients</span>
                  <span className="ent-stat-icon ent-stat-icon--teal" aria-hidden="true">
                    <UsersIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.total_patients}</strong>
                  <p className="ent-stat-hint">All patient records saved</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--red">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Emergency Cases</span>
                  <span className="ent-stat-icon ent-stat-icon--red" aria-hidden="true">
                    <HeartPulseIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.active_emergency_cases}</strong>
                  <p className="ent-stat-hint">Active visits in emergency care</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--blue">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Total Staff Members</span>
                  <span className="ent-stat-icon ent-stat-icon--blue" aria-hidden="true">
                    <ShieldCheckIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.total_staff}</strong>
                  <p className="ent-stat-hint">Registered hospital personnel</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--amber">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Pending Staff Approvals</span>
                  <span className="ent-stat-icon ent-stat-icon--amber" aria-hidden="true">
                    <ClockIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.pending_staff_approvals}</strong>
                  <p className="ent-stat-hint">Awaiting administrator review</p>
                </div>
              </article>
            </div>

            <div className="ent-kpi-grid ent-kpi-grid--3" style={{ marginTop: '1rem' }}>
              <article className="ent-stat-card ent-stat-card--green">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Approved Staff</span>
                  <span className="ent-stat-icon ent-stat-icon--green" aria-hidden="true">
                    <CheckCircleIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.approved_staff}</strong>
                  <p className="ent-stat-hint">Verified for hospital operations</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--slate">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Active / Inactive Staff</span>
                  <span className="ent-stat-icon ent-stat-icon--slate" aria-hidden="true">
                    <ActivityIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value ent-stat-value--compact">
                    {overview.active_staff} Active &middot; {overview.inactive_staff} Inactive
                  </strong>
                  <p className="ent-stat-hint">Account status overview</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--teal">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">On Duty / Off Duty / On Leave</span>
                  <span className="ent-stat-icon ent-stat-icon--teal" aria-hidden="true">
                    <ClockIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value ent-stat-value--compact">
                    {overview.on_duty_staff} / {overview.off_duty_staff} / {overview.on_leave_staff}
                  </strong>
                  <p className="ent-stat-hint">Live duty availability counts</p>
                </div>
              </article>
            </div>
          </section>

          {/* C. Hospital Bed Capacity */}
          <section className="dash-panel" aria-labelledby="admin-bed-heading">
            <header className="ent-section-head">
              <div>
                <h2 id="admin-bed-heading" className="ent-section-title">
                  Hospital Bed Capacity
                </h2>
                <p className="ent-section-sub">
                  Physical bed inventory, reservations, and patients awaiting allocation
                </p>
              </div>
              <Link to={ROUTES.bedManagement} className="staff-act-btn">
                Open Bed Management
              </Link>
            </header>

            <div className="ent-kpi-grid ent-kpi-grid--5">
              <article className="ent-stat-card ent-stat-card--slate">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Total Hospital Beds</span>
                  <span className="ent-stat-icon ent-stat-icon--slate" aria-hidden="true">
                    <BedIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.total_beds}</strong>
                  <p className="ent-stat-hint">Across all wards</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--green">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Available Beds</span>
                  <span className="ent-stat-icon ent-stat-icon--green" aria-hidden="true">
                    <CheckCircleIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.available_beds}</strong>
                  <p className="ent-stat-hint">Ready for allocation</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--red">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Occupied Beds</span>
                  <span className="ent-stat-icon ent-stat-icon--red" aria-hidden="true">
                    <BedIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.occupied_beds}</strong>
                  <p className="ent-stat-hint">Currently assigned</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--amber">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Temporarily Held</span>
                  <span className="ent-stat-icon ent-stat-icon--amber" aria-hidden="true">
                    <ClockIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.held_beds}</strong>
                  <p className="ent-stat-hint">Pending confirmation</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--blue">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Patients Awaiting Beds</span>
                  <span className="ent-stat-icon ent-stat-icon--blue" aria-hidden="true">
                    <UsersIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.patients_awaiting_beds}</strong>
                  <p className="ent-stat-hint">In waiting queue</p>
                </div>
              </article>
            </div>

            <div className="ent-occupancy-meter">
              <div className="ent-occupancy-meter-head">
                <span>Overall Bed Occupancy Rate</span>
                <span>
                  {overview.occupied_beds} / {overview.total_beds} occupied ({occupancyPct}%)
                </span>
              </div>
              <div className="ent-progress-track" aria-hidden="true">
                <div
                  className={`ent-progress-fill${
                    occupancyPct >= 90
                      ? ' ent-progress-fill--critical'
                      : occupancyPct >= 75
                        ? ' ent-progress-fill--high'
                        : ''
                  }`}
                  style={{ width: `${Math.min(100, occupancyPct)}%` }}
                />
              </div>
            </div>
          </section>

          {/* D. Hospital Operations Overview */}
          <section className="dash-panel" aria-labelledby="admin-ops-heading">
            <header className="ent-section-head">
              <div>
                <h2 id="admin-ops-heading" className="ent-section-title">
                  Hospital Operations Overview
                </h2>
                <p className="ent-section-sub">
                  Transfers and medical equipment readiness snapshot
                </p>
              </div>
            </header>

            <div className="ent-kpi-grid">
              <article className="ent-stat-card ent-stat-card--blue">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Pending Transfers</span>
                  <span className="ent-stat-icon ent-stat-icon--blue" aria-hidden="true">
                    <ArrowLeftRightIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.pending_transfers}</strong>
                  <p className="ent-stat-hint">Incoming &amp; outgoing</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--slate">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Total Equipment</span>
                  <span className="ent-stat-icon ent-stat-icon--slate" aria-hidden="true">
                    <StethoscopeIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.total_equipment ?? 0}</strong>
                  <p className="ent-stat-hint">Registered devices</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--green">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Available Equipment</span>
                  <span className="ent-stat-icon ent-stat-icon--green" aria-hidden="true">
                    <CheckCircleIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.available_equipment ?? 0}</strong>
                  <p className="ent-stat-hint">Ready for deployment</p>
                </div>
              </article>

              <article className="ent-stat-card ent-stat-card--amber">
                <div className="ent-stat-top">
                  <span className="ent-stat-label">Under Maintenance</span>
                  <span className="ent-stat-icon ent-stat-icon--amber" aria-hidden="true">
                    <ActivityIcon size={18} />
                  </span>
                </div>
                <div>
                  <strong className="ent-stat-value">{overview.maintenance_equipment ?? 0}</strong>
                  <p className="ent-stat-hint">Scheduled or in repair</p>
                </div>
              </article>
            </div>
          </section>

          {/* E. Emergency Cases by Priority + Department Bed Occupancy */}
          <div className="dash-grid-2">
            <PriorityPanel items={overview.priority_distribution} />

            <section className="dash-panel" aria-labelledby="admin-dept-cap-heading">
              <header className="ent-section-head" style={{ marginBottom: '0.75rem' }}>
                <div>
                  <h2 id="admin-dept-cap-heading" className="ent-section-title">
                    Department Bed Occupancy
                  </h2>
                  <p className="ent-section-sub">
                    Available and occupied capacity by department
                  </p>
                </div>
                <Link to={ROUTES.adminDepartments} className="staff-act-btn">
                  Manage
                </Link>
              </header>

              {departments.length === 0 ? (
                <p className="queue-empty">No departments configured yet.</p>
              ) : (
                <div className="ent-dept-list">
                  {departments.map((d) => (
                    <div key={d.id} className="ent-dept-row">
                      <div className="ent-dept-row-head">
                        <strong>{d.name}</strong>
                        <span className="ent-dept-row-meta">
                          {d.available_beds} avail &middot; {d.occupied_beds}/{d.total_beds} ({d.occupancy_percentage}%)
                        </span>
                      </div>
                      <div className="ent-progress-track" aria-hidden="true" style={{ height: 8 }}>
                        <div
                          className={`ent-progress-fill${
                            d.occupancy_percentage >= 90
                              ? ' ent-progress-fill--critical'
                              : d.occupancy_percentage >= 75
                                ? ' ent-progress-fill--high'
                                : ''
                          }`}
                          style={{ width: `${Math.min(100, d.occupancy_percentage)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* F. Active Resource Bundles */}
          <ResourceBundlesPanel
            title="Resource Bundle Allocations"
            bundles={bundles}
            userRole={userRole}
            onChanged={handleRefresh}
          />

          {/* G. Equipment Availability + Recent Hospital Activities */}
          <div className="dash-grid-2">
            <EquipmentPanel items={overview.equipment_summary} />
            <ActivityPanel events={overview.recent_audit_logs} />
          </div>
        </>
      ) : null}
    </div>
  )
}
