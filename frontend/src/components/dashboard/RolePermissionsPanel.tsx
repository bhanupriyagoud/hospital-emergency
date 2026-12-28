import { useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  fetchRolePermissions,
  updateRolePermissions,
} from '../../services/adminService.ts'
import type {
  HospitalRole,
  RolePermissionsMatrixResponse,
} from '../../types/api.ts'

interface RolePermissionsPanelProps {
  userRole: HospitalRole
}

export function RolePermissionsPanel({ userRole }: RolePermissionsPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [matrix, setMatrix] = useState<RolePermissionsMatrixResponse | null>(null)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    if (!isAdmin) return
    const controller = new AbortController()
    fetchRolePermissions(controller.signal)
      .then((res) => {
        setError(null)
        setMatrix(res)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load role permissions.')
      })
    return () => controller.abort()
  }, [isAdmin])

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

  const handleToggle = async (role: HospitalRole, permKey: string, currentVal: boolean) => {
    setBusyKey(`${role}:${permKey}`)
    setError(null)
    setNotice(null)
    try {
      const updated = await updateRolePermissions(role, { [permKey]: !currentVal })
      setMatrix((prev) =>
        prev
          ? {
              ...prev,
              roles: prev.roles.map((r) => (r.role === role ? updated : r)),
            }
          : prev,
      )
      setNotice(`Saved permission update for ${updated.role_label}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update permission.')
    } finally {
      setBusyKey(null)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Permission update error" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Saved" message={notice} /> : null}

      <section className="dash-panel">
        <header className="dash-panel-header">
          <div>
            <h2 className="dash-panel-title">Role &amp; Permission Matrix</h2>
            <p className="dash-panel-sub">
              Manage operational permissions for all five hospital staff roles. Hospital Administrator retains full authority.
            </p>
          </div>
        </header>

        {!matrix ? (
          <p className="queue-empty">Loading role permissions&hellip;</p>
        ) : (
          <div className="queue-table-wrap">
            <table className="queue-table">
              <thead>
                <tr>
                  <th>Permission</th>
                  {matrix.roles.map((r) => (
                    <th key={r.role} style={{ textAlign: 'center' }}>
                      {r.role_label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {matrix.catalog.map((perm) => (
                  <tr key={perm.key}>
                    <td>
                      <strong>{perm.label}</strong>
                      <div className="eq-device-meta">{perm.description}</div>
                    </td>
                    {matrix.roles.map((r) => {
                      const checked = Boolean(r.permissions[perm.key])
                      const isBusy = busyKey === `${r.role}:${perm.key}`
                      return (
                        <td key={r.role} style={{ textAlign: 'center' }}>
                          <input
                            type="checkbox"
                            aria-label={`${perm.label} for ${r.role_label}`}
                            checked={checked}
                            disabled={isBusy}
                            onChange={() => void handleToggle(r.role, perm.key, checked)}
                            style={{ width: 17, height: 17, cursor: 'pointer' }}
                          />
                        </td>
                      )
                    })}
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
