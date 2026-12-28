import { useMemo, useState } from 'react'
import {
  buildActiveResourceMaps,
  canAllocateBundles,
  formatBundleStatusLabel,
} from '../../services/resourceBundleService.ts'
import type {
  EncounterResponse,
  HospitalRole,
  PriorityLevel,
  ResourceBundleResponse,
} from '../../types/api.ts'

interface PatientQueuePanelProps {
  encounters: readonly EncounterResponse[]
  searchQuery: string
  userRole?: HospitalRole
  bundles?: readonly ResourceBundleResponse[]
  onRefresh?: () => void
  refreshing?: boolean
  onSelectEncounter?: (encounter: EncounterResponse) => void
  onManageBed?: (encounter: EncounterResponse) => void
  onAllocateBundle?: (encounter: EncounterResponse) => void
}

const FILTERS: ReadonlyArray<'ALL' | PriorityLevel> = [
  'ALL',
  'P1',
  'P2',
  'P3',
  'P4',
]

export function PatientQueuePanel({
  encounters,
  searchQuery,
  userRole,
  bundles = [],
  onRefresh,
  refreshing = false,
  onSelectEncounter,
  onManageBed,
  onAllocateBundle,
}: PatientQueuePanelProps) {
  const [priorityFilter, setPriorityFilter] = useState<'ALL' | PriorityLevel>(
    'ALL',
  )
  const [departmentFilter, setDepartmentFilter] = useState<string>('ALL')
  const showBundleAction = Boolean(onAllocateBundle && canAllocateBundles(userRole))
  const bundleMaps = useMemo(() => buildActiveResourceMaps(bundles), [bundles])

  const departmentOptions = useMemo(() => {
    return Array.from(new Set(encounters.map((entry) => entry.department))).sort()
  }, [encounters])

  const filteredEncounters = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return encounters.filter((entry) => {
      if (priorityFilter !== 'ALL' && entry.triage_priority !== priorityFilter) {
        return false
      }
      if (departmentFilter !== 'ALL' && entry.department !== departmentFilter) {
        return false
      }
      if (!query) return true
      return (
        entry.patient_code.toLowerCase().includes(query) ||
        entry.encounter_code.toLowerCase().includes(query) ||
        entry.patient_name.toLowerCase().includes(query) ||
        entry.department.toLowerCase().includes(query) ||
        entry.status_label.toLowerCase().includes(query) ||
        (entry.chief_complaint ?? '').toLowerCase().includes(query)
      )
    })
  }, [encounters, priorityFilter, departmentFilter, searchQuery])

  return (
    <section className="dash-panel pm-queue-panel" aria-labelledby="panel-queue-title">
      <header className="dash-panel-header dash-panel-header--wrap pm-queue-header">
        <div className="pm-queue-heading">
          <h2 id="panel-queue-title" className="dash-panel-title">
            Emergency Patient Queue
          </h2>
          <p className="dash-panel-sub">
            Registered emergency visits ordered by triage priority
          </p>
        </div>

        <div className="queue-controls pm-queue-controls">
          {departmentOptions.length > 0 ? (
            <select
              aria-label="Filter queue by department"
              className="queue-dept-select"
              value={departmentFilter}
              onChange={(e) => setDepartmentFilter(e.target.value)}
            >
              <option value="ALL">All Departments</option>
              {departmentOptions.map((dept) => (
                <option key={dept} value={dept}>
                  {dept}
                </option>
              ))}
            </select>
          ) : null}

          <div
            className="queue-filter-group"
            role="group"
            aria-label="Filter queue by priority"
          >
            {FILTERS.map((filter) => (
              <button
                key={filter}
                type="button"
                className={`queue-filter-btn${priorityFilter === filter ? ' queue-filter-btn--active' : ''}`}
                aria-pressed={priorityFilter === filter}
                onClick={() => setPriorityFilter(filter)}
              >
                {filter === 'ALL' ? 'All' : filter}
              </button>
            ))}
          </div>

          {onRefresh ? (
            <button
              type="button"
              className="queue-refresh-btn"
              onClick={onRefresh}
              disabled={refreshing}
            >
              {refreshing ? 'Refreshing…' : 'Refresh'}
            </button>
          ) : null}
        </div>
      </header>

      <div className="queue-table-wrap pm-table-wrap">
        <table className="queue-table pm-queue-table">
          <thead>
            <tr>
              <th className="pm-col-id">Patient ID</th>
              <th className="pm-col-name">Patient Name</th>
              <th className="pm-col-id">Encounter ID</th>
              <th className="pm-col-priority">Priority</th>
              <th className="pm-col-dept">Department</th>
              <th className="pm-col-req">Bed Req.</th>
              <th className="pm-col-alloc">Bed Allocation Status</th>
              <th className="pm-col-status">Status</th>
              {onManageBed || showBundleAction ? (
                <th className="pm-col-actions">Actions</th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {filteredEncounters.length > 0 ? (
              filteredEncounters.map((entry) => {
                const encBundle = bundleMaps.byEncounterId.get(entry.id)
                return (
                <tr
                  key={entry.id}
                  className={onSelectEncounter ? 'clickable-table-row' : undefined}
                  tabIndex={onSelectEncounter ? 0 : undefined}
                  onClick={() => onSelectEncounter?.(entry)}
                  onKeyDown={(event) => {
                    if (
                      onSelectEncounter &&
                      (event.key === 'Enter' || event.key === ' ')
                    ) {
                      event.preventDefault()
                      onSelectEncounter(entry)
                    }
                  }}
                >
                  <td className="queue-id pm-col-id" title={entry.patient_code}>
                    {entry.patient_code}
                  </td>
                  <td className="pm-col-name">
                    <span className="queue-patient-name" title={entry.patient_name}>
                      {entry.patient_name}
                    </span>
                    {entry.chief_complaint ? (
                      <span className="queue-patient-sub" title={entry.chief_complaint}>
                        {entry.chief_complaint}
                      </span>
                    ) : null}
                  </td>
                  <td className="queue-id pm-col-id" title={entry.encounter_code}>
                    {entry.encounter_code}
                  </td>
                  <td className="pm-col-priority">
                    <span
                      className={`queue-priority queue-priority--${entry.triage_priority}`}
                    >
                      {entry.triage_priority}
                    </span>
                  </td>
                  <td className="pm-col-dept" title={entry.department}>
                    {entry.department}
                  </td>
                  <td className="pm-col-req">
                    <span className={`bed-req-badge bed-req-badge--${entry.bed_requirement}`}>
                      {entry.bed_requirement_label}
                    </span>
                  </td>
                  <td className="pm-col-alloc">
                    <span
                      className={`bed-alloc-badge bed-alloc-badge--${entry.bed_allocation_status}`}
                    >
                      {entry.assigned_bed_code
                        ? `${entry.bed_allocation_status_label} (${entry.assigned_bed_code})`
                        : entry.bed_allocation_status_label}
                    </span>
                    {encBundle ? (
                      <span className="queue-bundle-meta">
                        <span className={`bundle-status-pill bundle-status-pill--${encBundle.status}`}>
                          {formatBundleStatusLabel(encBundle.status)} &middot; {encBundle.bundle_code}
                        </span>
                      </span>
                    ) : null}
                  </td>
                  <td className="pm-col-status">
                    <span className="queue-status">{entry.status_label}</span>
                  </td>
                  {onManageBed || showBundleAction ? (
                    <td className="pm-col-actions">
                      <div className="pm-actions-cell">
                        {onManageBed ? (
                          <button
                            type="button"
                            className="queue-refresh-btn pm-action-btn"
                            onClick={(event) => {
                              event.stopPropagation()
                              onManageBed(entry)
                            }}
                          >
                            Manage Bed
                          </button>
                        ) : null}
                        {showBundleAction && onAllocateBundle ? (
                          <button
                            type="button"
                            className="staff-act-btn staff-act-btn--approve pm-action-btn"
                            onClick={(event) => {
                              event.stopPropagation()
                              onAllocateBundle(entry)
                            }}
                          >
                            {encBundle?.status === 'held'
                              ? 'Manage Bundle'
                              : 'Allocate Resource Bundle'}
                          </button>
                        ) : null}
                      </div>
                    </td>
                  ) : null}
                </tr>
                )
              })
            ) : (
              <tr>
                <td colSpan={onManageBed || showBundleAction ? 9 : 8} className="queue-empty">
                  {encounters.length === 0
                    ? 'No patient visits have been recorded yet.'
                    : 'No patient visits match the current filter or search term.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
