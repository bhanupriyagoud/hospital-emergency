import { useCallback, useEffect, useState } from 'react'
import { useRealtimeEvents } from '../hooks/useRealtimeEvents.ts'
import { FloatingAssistant } from '../components/assistant/FloatingAssistant.tsx'
import { AlertBanner } from '../components/AlertBanner.tsx'
import { ActivityPanel } from '../components/dashboard/ActivityPanel.tsx'
import { BedAllocationModal } from '../components/dashboard/BedAllocationModal.tsx'
import { BedOccupancyPanel } from '../components/dashboard/BedOccupancyPanel.tsx'
import { DashboardSidebar } from '../components/dashboard/DashboardSidebar.tsx'
import { DashboardTopbar } from '../components/dashboard/DashboardTopbar.tsx'
import { EquipmentPanel } from '../components/dashboard/EquipmentPanel.tsx'
import { KpiCard } from '../components/dashboard/KpiCard.tsx'
import type { KpiCardData } from '../components/dashboard/KpiCard.tsx'
import { ModulePlaceholderView } from '../components/dashboard/ModulePlaceholderView.tsx'
import { PatientQueuePanel } from '../components/dashboard/PatientQueuePanel.tsx'
import { PriorityPanel } from '../components/dashboard/PriorityPanel.tsx'
import { RecordDetailModal } from '../components/dashboard/RecordDetailModal.tsx'
import { ResourceBundleModal } from '../components/dashboard/ResourceBundleModal.tsx'
import { StaffPanel } from '../components/dashboard/StaffPanel.tsx'
import { SIDEBAR_MODULE_META } from '../config/navigation.ts'
import { ROUTES, useRouter } from '../router/router.ts'
import type { AppRoute } from '../router/router.ts'
import { ApiError } from '../services/api.ts'
import { fetchDashboardSummary } from '../services/dashboardService.ts'
import { fetchResourceBundles } from '../services/resourceBundleService.ts'
import type {
  DashboardSummaryResponse,
  EncounterResponse,
  ResourceBundleResponse,
  SearchResultItem,
  UserPublic,
} from '../types/api.ts'
import '../styles/dashboard.css'

interface DashboardPageProps {
  user: UserPublic
  onLogout: () => void
  onUserUpdated: (updated: UserPublic) => void
}

function buildKpiCards(summary: DashboardSummaryResponse): KpiCardData[] {
  const { kpis } = summary
  return [
    {
      id: 'active',
      label: 'Active Emergency Cases',
      value: String(kpis.active_cases),
      meta: `${kpis.critical_cases} P1 critical · ${kpis.emergent_cases} P2 emergent`,
      trend: kpis.active_cases === 0 ? 'None' : 'Live DB',
      tone: 'teal',
    },
    {
      id: 'waiting',
      label: 'Waiting Cases',
      value: String(kpis.waiting_cases),
      meta:
        kpis.avg_wait_minutes === null
          ? 'Avg wait time: —'
          : `Avg wait time: ${kpis.avg_wait_minutes} min`,
      trend: kpis.waiting_cases === 0 ? 'None' : 'Active',
      tone: 'amber',
    },
    {
      id: 'beds',
      label: 'Available Beds',
      value: String(kpis.available_beds),
      meta: `${kpis.occupied_beds} / ${kpis.total_beds} occupied`,
      trend: `${kpis.occupancy_percentage}% util.`,
      tone: 'blue',
    },
    {
      id: 'transfers',
      label: 'Pending Transfers',
      value: String(kpis.pending_transfers),
      meta: `${kpis.incoming_transfers} incoming · ${kpis.outgoing_transfers} outgoing`,
      trend: `${kpis.urgent_transfers} urgent`,
      tone: 'navy',
    },
  ]
}

export function DashboardPage({ user, onLogout, onUserUpdated }: DashboardPageProps) {
  const { pathname } = useRouter()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedRecord, setSelectedRecord] = useState<SearchResultItem | null>(
    null,
  )
  const [bedModalEncounter, setBedModalEncounter] =
    useState<EncounterResponse | null>(null)
  const [bundleModalEncounter, setBundleModalEncounter] =
    useState<EncounterResponse | null>(null)
  const [summary, setSummary] = useState<DashboardSummaryResponse | null>(null)
  const [overviewBundles, setOverviewBundles] = useState<ResourceBundleResponse[]>([])
  const [error, setError] = useState<string | null>(null)
  const [initialLoading, setInitialLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [reloadTick, setReloadTick] = useState(0)

  const currentRoute = pathname as AppRoute
  const meta =
    SIDEBAR_MODULE_META[currentRoute] ?? SIDEBAR_MODULE_META[ROUTES.dashboard]
  const isOverview = currentRoute === ROUTES.dashboard

  useEffect(() => {
    document.title = `${meta.title} | MedCoord Command Portal`
  }, [meta.title])

  useEffect(() => {
    if (!isOverview) return
    const controller = new AbortController()
    let timedOut = false
    const timeoutId = window.setTimeout(() => {
      timedOut = true
      controller.abort()
    }, 12_000)

    Promise.all([
      fetchDashboardSummary(controller.signal),
      fetchResourceBundles({}, controller.signal).catch(() => []),
    ])
      .then(([data, bundleRows]) => {
        setError(null)
        setSummary(data)
        setOverviewBundles(Array.isArray(bundleRows) ? bundleRows : [])
      })
      .catch((err: unknown) => {
        if (timedOut) {
          setError(
            'Dashboard request timed out while waiting for the server. Please verify the backend is running and click Retry.',
          )
          return
        }
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load dashboard overview. Please try again.',
        )
      })
      .finally(() => {
        window.clearTimeout(timeoutId)
        if (!controller.signal.aborted || timedOut) {
          setInitialLoading(false)
          setRefreshing(false)
        }
      })

    return () => {
      window.clearTimeout(timeoutId)
      controller.abort()
    }
  }, [isOverview, reloadTick])

  const handleRefresh = useCallback(() => {
    setError(null)
    setRefreshing(true)
    if (summary === null) setInitialLoading(true)
    setReloadTick((prev) => prev + 1)
  }, [summary])

  const connectionStatus = useRealtimeEvents({
    enabled: user.role !== 'patient',
    onEventRefresh: () => {
      setReloadTick((prev) => prev + 1)
    },
    onSnapshotRecover: () => {
      setReloadTick((prev) => prev + 1)
    },
  })

  const loading = isOverview && initialLoading && summary === null && error === null

  const isEmptyDatabase =
    summary !== null &&
    summary.kpis.active_cases === 0 &&
    summary.kpis.total_beds === 0 &&
    summary.equipment.length === 0 &&
    summary.staff.length === 0

  return (
    <div className="dash-shell">
      <DashboardSidebar
        user={user}
        onLogout={onLogout}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="dash-main-col">
        <DashboardTopbar
          title={meta.title}
          subtitle={meta.subtitle}
          user={user}
          searchQuery={searchQuery}
          connectionStatus={connectionStatus}
          onSearchChange={setSearchQuery}
          onSelectSearchResult={setSelectedRecord}
          onOpenMenu={() => setSidebarOpen(true)}
          onLogout={onLogout}
        />

        <main className="dash-content" key={currentRoute}>
          {isOverview ? (
            <>
              {error ? (
                <div className="dash-module-view">
                  <AlertBanner
                    variant="error"
                    title="Dashboard load failed"
                    message={error}
                  />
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

              {loading ? (
                <section className="dash-panel" aria-live="polite">
                  <p className="queue-empty">
                    Loading dashboard overview&hellip;
                  </p>
                </section>
              ) : null}

              {summary ? (
                <>
                  {isEmptyDatabase ? (
                    <AlertBanner
                      variant="notice"
                      title="No patient visits recorded yet"
                      message="Register incoming patients from Emergency Intake to populate dashboard metrics and the patient queue."
                    />
                  ) : null}

                  <section
                    className="dash-kpi-grid"
                    aria-label="Key performance indicators"
                  >
                    {buildKpiCards(summary).map((kpi) => (
                      <KpiCard key={kpi.id} kpi={kpi} />
                    ))}
                  </section>

                  <section
                    className="dash-bed-summary-strip"
                    aria-label="Bed allocation summary"
                  >
                    <article className="bed-stat-card bed-stat-card--available">
                      <span className="bed-stat-label">Total Available Beds</span>
                      <strong className="bed-stat-value">
                        {summary.kpis.available_beds}
                      </strong>
                    </article>
                    <article className="bed-stat-card bed-stat-card--held">
                      <span className="bed-stat-label">Beds Temporarily Held</span>
                      <strong className="bed-stat-value">
                        {summary.kpis.held_beds}
                      </strong>
                    </article>
                    <article className="bed-stat-card bed-stat-card--occupied">
                      <span className="bed-stat-label">Occupied Beds</span>
                      <strong className="bed-stat-value">
                        {summary.kpis.occupied_beds}
                      </strong>
                    </article>
                    <article className="bed-stat-card bed-stat-card--awaiting">
                      <span className="bed-stat-label">Patients Awaiting Beds</span>
                      <strong className="bed-stat-value">
                        {summary.kpis.patients_awaiting_beds}
                      </strong>
                    </article>
                    <article className="bed-stat-card bed-stat-card--none">
                      <span className="bed-stat-label">
                        Patients Not Requiring Beds
                      </span>
                      <strong className="bed-stat-value">
                        {summary.kpis.patients_no_bed_required}
                      </strong>
                    </article>
                  </section>

                  <div className="dash-grid-2">
                    <PriorityPanel items={summary.priority_distribution} />
                    <BedOccupancyPanel departments={summary.bed_occupancy} />
                  </div>

                  <div className="dash-grid-2">
                    <EquipmentPanel items={summary.equipment} />
                    <StaffPanel groups={summary.staff} />
                  </div>

                  <div className="dash-grid-queue">
                    <PatientQueuePanel
                      encounters={summary.patient_queue}
                      searchQuery={searchQuery}
                      userRole={user.role}
                      bundles={overviewBundles}
                      onRefresh={handleRefresh}
                      refreshing={refreshing}
                      onManageBed={setBedModalEncounter}
                      onAllocateBundle={setBundleModalEncounter}
                      onSelectEncounter={(entry) =>
                        setSelectedRecord({
                          type: 'encounter',
                          id: entry.id,
                          primary_code: entry.encounter_code,
                          secondary_code: entry.patient_code,
                          title: entry.patient_name,
                          subtitle:
                            entry.chief_complaint ??
                            `Visit in ${entry.department}`,
                          department_or_zone: entry.department,
                          priority: entry.triage_priority,
                          status: entry.status_label,
                          timestamp: entry.arrived_at,
                          age: entry.age,
                          gender: entry.gender,
                          contact_number: entry.contact_number,
                          address: entry.address,
                          chief_complaint: entry.chief_complaint,
                          is_synthetic: entry.is_synthetic,
                        })
                      }
                    />
                    <ActivityPanel events={summary.recent_activity} />
                  </div>
                </>
              ) : null}
            </>
          ) : (
            <ModulePlaceholderView
              meta={meta}
              user={user}
              userRole={user.role}
              currentUserId={user.id}
              searchQuery={searchQuery}
              refreshToken={reloadTick}
              onDataChanged={handleRefresh}
              onSelectRecord={setSelectedRecord}
              onManageBed={setBedModalEncounter}
              onAllocateBundle={setBundleModalEncounter}
              onUserUpdated={onUserUpdated}
            />
          )}

          <footer className="dash-footer">
            MedCoord Hospital Operations Command Centre
          </footer>
        </main>
      </div>

      <RecordDetailModal
        item={selectedRecord}
        userRole={user.role}
        onClose={() => setSelectedRecord(null)}
        onAllocateBundle={setBundleModalEncounter}
      />

      <BedAllocationModal
        key={bedModalEncounter?.id ?? 'none'}
        encounter={bedModalEncounter}
        onClose={() => setBedModalEncounter(null)}
        onChanged={handleRefresh}
      />

      <ResourceBundleModal
        key={bundleModalEncounter?.id ?? 'bundle-none'}
        encounter={bundleModalEncounter}
        userRole={user.role}
        onClose={() => setBundleModalEncounter(null)}
        onChanged={handleRefresh}
      />

      <FloatingAssistant />
    </div>
  )
}
