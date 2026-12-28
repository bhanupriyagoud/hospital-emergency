import { useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { DownloadIcon } from '../Icons.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  downloadAdminReportCsv,
  fetchAdminReport,
} from '../../services/adminService.ts'
import type { AdminReportResponse, HospitalRole } from '../../types/api.ts'

interface AdminReportsPanelProps {
  userRole: HospitalRole
}

const REPORT_OPTIONS = [
  { value: 'patients', label: 'Patient Registrations' },
  { value: 'emergencies', label: 'Emergency Cases' },
  { value: 'priorities', label: 'Priority-Wise Patients' },
  { value: 'beds', label: 'Bed Occupancy' },
  { value: 'departments', label: 'Department Performance' },
  { value: 'staff_availability', label: 'Staff Availability' },
  { value: 'staff_approvals', label: 'Staff Approvals' },
  { value: 'equipment', label: 'Equipment Availability' },
  { value: 'transfers', label: 'Patient Transfers' },
] as const

export function AdminReportsPanel({ userRole }: AdminReportsPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [reportType, setReportType] = useState<string>('patients')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [report, setReport] = useState<AdminReportResponse | null>(null)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!isAdmin) return
    const controller = new AbortController()
    fetchAdminReport(
      {
        report_type: reportType,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      },
      controller.signal,
    )
      .then((res) => {
        setError(null)
        setReport(res)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Could not load report.')
      })
    return () => controller.abort()
  }, [isAdmin, reportType, startDate, endDate])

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

  const handleExport = async () => {
    setExporting(true)
    setError(null)
    try {
      const blob = await downloadAdminReportCsv({
        report_type: reportType,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `medcoord_${reportType}_report.csv`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'CSV export failed.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Report error" message={error} /> : null}

      <section className="dash-panel">
        <header className="dash-panel-header dash-panel-header--wrap">
          <div>
            <h2 className="dash-panel-title">{report?.title ?? 'Reports & Analytics'}</h2>
            <p className="dash-panel-sub">
              Live database reports with date filtering and CSV export
            </p>
          </div>
          <button
            type="button"
            className="btn-primary bed-action-btn"
            disabled={exporting || !report}
            onClick={() => void handleExport()}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
          >
            <DownloadIcon size={15} />
            {exporting ? 'Exporting...' : 'Export CSV'}
          </button>
        </header>

        <div className="intake-grid" style={{ marginBottom: '1rem' }}>
          <select
            className="form-select"
            aria-label="Report type"
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
          >
            {REPORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <input
            type="date"
            className="form-input"
            aria-label="Start date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
          <input
            type="date"
            className="form-input"
            aria-label="End date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </div>

        {report && Object.keys(report.summary).length > 0 ? (
          <div className="eq-kpi-grid" style={{ marginBottom: '1rem' }}>
            {Object.entries(report.summary).map(([key, value]) => (
              <div key={key} className="eq-kpi-card">
                <div className="eq-kpi-label">{key.replace(/_/g, ' ')}</div>
                <div className="eq-kpi-value">{String(value)}</div>
              </div>
            ))}
          </div>
        ) : null}

        {!report ? (
          <p className="queue-empty">Generating report&hellip;</p>
        ) : report.rows.length === 0 ? (
          <p className="queue-empty">No records match this report filter.</p>
        ) : (
          <div className="queue-table-wrap">
            <table className="queue-table">
              <thead>
                <tr>
                  {report.columns.map((col) => (
                    <th key={col} style={{ textTransform: 'capitalize' }}>
                      {col.replace(/_/g, ' ')}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.rows.map((row, idx) => (
                  <tr key={idx}>
                    {report.columns.map((col) => (
                      <td key={col}>{row[col] ?? '—'}</td>
                    ))}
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
