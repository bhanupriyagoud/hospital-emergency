import { useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon, SearchIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import { fetchRecentEncounters } from '../../services/patientService.ts'
import type {
  EncounterResponse,
  RecentEncountersPageResponse,
} from '../../types/api.ts'

interface RecentlyRegisteredPatientsPanelProps {
  refreshTrigger: number
  onSelectPatient: (encounter: EncounterResponse) => void
}

const PAGE_SIZE = 5

function formatDate(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString([], {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatGender(value: string): string {
  return value.replace(/_/g, ' ')
}

export function RecentlyRegisteredPatientsPanel({
  refreshTrigger,
  onSelectPatient,
}: RecentlyRegisteredPatientsPanelProps) {
  const [searchInput, setSearchInput] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<RecentEncountersPageResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim())
      setPage(1)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      setLoading(true)
      setError(null)
      const result = await fetchRecentEncounters(
        {
          query: debouncedQuery || undefined,
          page,
          pageSize: PAGE_SIZE,
        },
        controller.signal,
      )
      setData(result)
    }

    load()
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load recently registered patients.',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      })

    return () => controller.abort()
  }, [debouncedQuery, page, refreshTrigger])

  const items = data?.items ?? []
  const total = data?.total ?? 0
  const totalPages = data?.total_pages ?? 1
  const currentPage = data?.page ?? page

  return (
    <section className="dash-panel" aria-labelledby="recent-patients-title">
      <header className="dash-panel-header dash-panel-header--wrap">
        <div>
          <h2 id="recent-patients-title" className="dash-panel-title">
            Recently Registered Patients
          </h2>
          <p className="dash-panel-sub">
            Most recent patient registrations shown first ({total} total). Click
            any row to view full details.
          </p>
        </div>

        <div className="dash-search-box recent-search-box">
          <SearchIcon size={15} className="dash-search-icon" />
          <input
            type="text"
            className={`dash-search-input recent-search-input${searchInput ? ' dash-search-input--has-clear' : ''}`}
            placeholder="Search name, ID, mobile, or dept..."
            aria-label="Search recently registered patients"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          {searchInput ? (
            <button
              type="button"
              className="dash-search-clear"
              onClick={() => setSearchInput('')}
              aria-label="Clear recent patients search"
            >
              <CloseIcon size={13} />
            </button>
          ) : null}
        </div>
      </header>

      {error ? (
        <AlertBanner
          variant="error"
          title="Could not load patient records"
          message={error}
        />
      ) : null}

      <div className="queue-table-wrap">
        <table className="queue-table recent-patients-table">
          <thead>
            <tr>
              <th>Patient ID</th>
              <th>Patient Name</th>
              <th>Age</th>
              <th>Gender</th>
              <th>Mobile Number</th>
              <th>Department</th>
              <th>Encounter ID</th>
              <th>Triage Priority</th>
              <th>Registration Date</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading && !data ? (
              <tr>
                <td colSpan={10} className="queue-empty">
                  Loading registered patients&hellip;
                </td>
              </tr>
            ) : items.length > 0 ? (
              items.map((entry) => (
                <tr
                  key={entry.id}
                  className="clickable-table-row"
                  tabIndex={0}
                  onClick={() => onSelectPatient(entry)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onSelectPatient(entry)
                    }
                  }}
                >
                  <td className="queue-id">{entry.patient_code}</td>
                  <td>
                    <span className="queue-patient-name">
                      {entry.patient_name}
                    </span>
                  </td>
                  <td>{entry.age}</td>
                  <td style={{ textTransform: 'capitalize' }}>
                    {formatGender(entry.gender)}
                  </td>
                  <td className="queue-wait">{entry.contact_number}</td>
                  <td>{entry.department}</td>
                  <td className="queue-id">{entry.encounter_code}</td>
                  <td>
                    <span
                      className={`queue-priority queue-priority--${entry.triage_priority}`}
                    >
                      {entry.triage_priority}
                    </span>
                  </td>
                  <td className="queue-wait">
                    {formatDate(entry.registered_at)}
                  </td>
                  <td>
                    <span className="queue-status">{entry.status_label}</span>
                  </td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={10} className="queue-empty">
                  {debouncedQuery
                    ? `No registered patients match "${debouncedQuery}".`
                    : 'No patients registered yet.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {total > 0 ? (
        <div className="pagination-bar">
          <span className="pagination-info">
            Page {currentPage} of {totalPages} &middot; {total} record
            {total === 1 ? '' : 's'}
          </span>
          <div className="pagination-actions">
            <button
              type="button"
              className="queue-refresh-btn"
              disabled={currentPage <= 1 || loading}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </button>
            <button
              type="button"
              className="queue-refresh-btn"
              disabled={currentPage >= totalPages || loading}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
