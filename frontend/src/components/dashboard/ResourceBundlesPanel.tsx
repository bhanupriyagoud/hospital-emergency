import { useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import {
  canAllocateBundles,
  cancelResourceBundle,
  confirmResourceBundle,
  expireOverdueResourceBundles,
  formatBundleStatusLabel,
} from '../../services/resourceBundleService.ts'
import type {
  HospitalRole,
  ResourceBundleResponse,
  ResourceHoldStatus,
} from '../../types/api.ts'

interface ResourceBundlesPanelProps {
  title?: string
  bundles: readonly ResourceBundleResponse[]
  userRole: HospitalRole
  onChanged: () => void
}

function fmtDT(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], {
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function ResourceBundlesPanel({
  title = 'Resource Bundle Allocations',
  bundles,
  userRole,
  onChanged,
}: ResourceBundlesPanelProps) {
  const isAuthorized = canAllocateBundles(userRole)
  const [statusFilter, setStatusFilter] = useState<'ALL' | ResourceHoldStatus>('ALL')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [sweeping, setSweeping] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const filtered =
    statusFilter === 'ALL'
      ? bundles
      : bundles.filter((b) => b.status === statusFilter)

  const heldCount = bundles.filter((b) => b.status === 'held').length
  const confirmedCount = bundles.filter((b) => b.status === 'confirmed').length
  const expiredCount = bundles.filter((b) => b.status === 'expired').length
  const cancelledCount = bundles.filter((b) => b.status === 'cancelled').length

  const handleConfirm = async (bundle: ResourceBundleResponse) => {
    if (!isAuthorized || busyId) return
    setBusyId(bundle.id)
    setError(null)
    setNotice(null)
    try {
      const updated = await confirmResourceBundle(bundle.id)
      setNotice(`Confirmed bundle ${updated.bundle_code}. Assigned resources updated.`)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to confirm bundle.')
      onChanged()
    } finally {
      setBusyId(null)
    }
  }

  const handleCancel = async (bundle: ResourceBundleResponse) => {
    if (!isAuthorized || busyId) return
    if (
      !window.confirm(
        `Cancel hold ${bundle.bundle_code}? Reserved bed, equipment, and staff will be released.`,
      )
    ) {
      return
    }
    setBusyId(bundle.id)
    setError(null)
    setNotice(null)
    try {
      const updated = await cancelResourceBundle(bundle.id)
      setNotice(`Cancelled bundle ${updated.bundle_code}. Reserved resources released.`)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to cancel bundle.')
      onChanged()
    } finally {
      setBusyId(null)
    }
  }

  const handleSweepExpired = async () => {
    if (!isAuthorized || sweeping) return
    setSweeping(true)
    setError(null)
    setNotice(null)
    try {
      const res = await expireOverdueResourceBundles()
      setNotice(
        res.expired_count > 0
          ? `Expired ${res.expired_count} overdue hold(s): ${res.expired_bundle_codes.join(', ')}.`
          : 'No overdue holds found.',
      )
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sweep overdue holds.')
    } finally {
      setSweeping(false)
    }
  }

  return (
    <section className="dash-panel" aria-labelledby="resource-bundles-panel-title">
      <header className="dash-panel-header dash-panel-header--wrap">
        <div>
          <h2 id="resource-bundles-panel-title" className="dash-panel-title">
            {title}
          </h2>
          <p className="dash-panel-sub">
            {heldCount} Held &middot; {confirmedCount} Confirmed &middot; {expiredCount} Expired &middot;{' '}
            {cancelledCount} Cancelled
          </p>
        </div>

        <div className="queue-controls">
          <select
            aria-label="Filter bundles by status"
            className="queue-dept-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'ALL' | ResourceHoldStatus)}
          >
            <option value="ALL">All Statuses</option>
            <option value="held">HELD</option>
            <option value="confirmed">CONFIRMED</option>
            <option value="expired">EXPIRED</option>
            <option value="cancelled">CANCELLED</option>
          </select>

          {isAuthorized ? (
            <button
              type="button"
              className="queue-refresh-btn"
              disabled={sweeping}
              onClick={() => void handleSweepExpired()}
            >
              {sweeping ? 'Checking…' : 'Expire Overdue'}
            </button>
          ) : null}
        </div>
      </header>

      {error ? (
        <div style={{ marginBottom: '0.75rem' }}>
          <AlertBanner variant="error" title="Bundle action failed" message={error} />
        </div>
      ) : null}

      {notice ? (
        <div style={{ marginBottom: '0.75rem' }}>
          <AlertBanner variant="notice" title="Bundles updated" message={notice} />
        </div>
      ) : null}

      <div className="queue-table-wrap">
        <table className="queue-table">
          <thead>
            <tr>
              <th>Bundle Code</th>
              <th>Status</th>
              <th>Patient / Encounter</th>
              <th>Department</th>
              <th>Bed</th>
              <th>Equipment</th>
              <th>Qualified Staff</th>
              <th>Created / Expires</th>
              {isAuthorized ? <th>Actions</th> : null}
            </tr>
          </thead>
          <tbody>
            {filtered.length > 0 ? (
              filtered.map((bundle) => {
                const bed = bundle.items.find((i) => i.resource_type === 'bed')
                const eqList = bundle.items.filter((i) => i.resource_type === 'equipment')
                const staff = bundle.items.find((i) => i.resource_type === 'staff')
                const busy = busyId === bundle.id
                return (
                  <tr key={bundle.id}>
                    <td className="queue-id">{bundle.bundle_code}</td>
                    <td>
                      <span className={`bundle-status-pill bundle-status-pill--${bundle.status}`}>
                        {formatBundleStatusLabel(bundle.status)}
                      </span>
                    </td>
                    <td>
                      <span className="queue-patient-name">{bundle.patient_code}</span>
                      <span className="queue-patient-sub">{bundle.encounter_code}</span>
                    </td>
                    <td>{bundle.department}</td>
                    <td className="queue-id">{bed ? bed.resource_code : '—'}</td>
                    <td>
                      {eqList.length > 0
                        ? eqList.map((e) => e.resource_code).join(', ')
                        : '—'}
                    </td>
                    <td>
                      {staff ? (
                        <span title={staff.resource_label}>{staff.resource_code}</span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td>
                      <span className="queue-patient-name">{fmtDT(bundle.created_at)}</span>
                      <span className="queue-patient-sub">Exp: {fmtDT(bundle.expires_at)}</span>
                    </td>
                    {isAuthorized ? (
                      <td>
                        {bundle.status === 'held' ? (
                          <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                            <button
                              type="button"
                              className="staff-act-btn staff-act-btn--approve"
                              disabled={busy}
                              onClick={() => void handleConfirm(bundle)}
                            >
                              {busy ? '…' : 'Confirm'}
                            </button>
                            <button
                              type="button"
                              className="staff-act-btn staff-act-btn--danger"
                              disabled={busy}
                              onClick={() => void handleCancel(bundle)}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <span>—</span>
                        )}
                      </td>
                    ) : null}
                  </tr>
                )
              })
            ) : (
              <tr>
                <td colSpan={isAuthorized ? 9 : 8} className="queue-empty">
                  {bundles.length === 0
                    ? 'No resource bundles have been requested yet.'
                    : 'No resource bundles match the selected status filter.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
