import { useCallback, useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import type { ModuleMetadata } from '../../config/navigation.ts'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  fetchActivity,
  fetchBedOccupancy,
  fetchTransfers,
} from '../../services/dashboardService.ts'
import { fetchEncounters } from '../../services/patientService.ts'
import { fetchResourceBundles } from '../../services/resourceBundleService.ts'
import type {
  ActivityEventResponse,
  DepartmentOccupancyItem,
  EncounterResponse,
  HospitalRole,
  ResourceBundleResponse,
  SearchResultItem,
  TransferResponse,
  UserPublic,
} from '../../types/api.ts'
import { AccountSettingsPanel } from './AccountSettingsPanel.tsx'
import { ActivityPanel } from './ActivityPanel.tsx'
import { AdminApprovalsPanel } from './AdminApprovalsPanel.tsx'
import { AdminDashboardPanel } from './AdminDashboardPanel.tsx'
import { AdminReportsPanel } from './AdminReportsPanel.tsx'
import { BedManagementWorkspace } from './BedManagementWorkspace.tsx'
import { DepartmentManagementPanel } from './DepartmentManagementPanel.tsx'
import { EmergencyIntakePanel } from './EmergencyIntakePanel.tsx'
import { EquipmentManagementWorkspace } from './EquipmentManagementWorkspace.tsx'
import { PatientQueuePanel } from './PatientQueuePanel.tsx'
import { RecentlyRegisteredPatientsPanel } from './RecentlyRegisteredPatientsPanel.tsx'
import { RolePermissionsPanel } from './RolePermissionsPanel.tsx'
import { StaffAvailabilityPanel } from './StaffAvailabilityPanel.tsx'
import { StaffManagementWorkspace } from './StaffManagementWorkspace.tsx'
import { TransfersPanel } from './TransfersPanel.tsx'

interface ModulePlaceholderViewProps {
  meta: ModuleMetadata
  user?: UserPublic
  userRole: HospitalRole
  currentUserId?: string
  searchQuery: string
  refreshToken: number
  onDataChanged: () => void
  onSelectRecord: (item: SearchResultItem) => void
  onManageBed: (encounter: EncounterResponse) => void
  onAllocateBundle?: (encounter: EncounterResponse) => void
  onUserUpdated?: (updated: UserPublic) => void
}

function encounterToSearchItem(entry: EncounterResponse): SearchResultItem {
  return {
    type: 'encounter',
    id: entry.id,
    primary_code: entry.encounter_code,
    secondary_code: entry.patient_code,
    title: entry.patient_name,
    subtitle: entry.chief_complaint ?? `Visit in ${entry.department}`,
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
  }
}

export function ModulePlaceholderView({
  meta,
  user,
  userRole,
  currentUserId,
  searchQuery,
  refreshToken,
  onDataChanged,
  onSelectRecord,
  onManageBed,
  onAllocateBundle,
  onUserUpdated,
}: ModulePlaceholderViewProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [encounters, setEncounters] = useState<EncounterResponse[] | null>(null)
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [beds, setBeds] = useState<DepartmentOccupancyItem[] | null>(null)
  const [transfers, setTransfers] = useState<TransferResponse[] | null>(null)
  const [activity, setActivity] = useState<ActivityEventResponse[] | null>(null)

  const handleRefresh = useCallback(() => {
    setReloadTick((prev) => prev + 1)
  }, [])

  const handleIntakeRegistered = useCallback(() => {
    setReloadTick((prev) => prev + 1)
    onDataChanged()
  }, [onDataChanged])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    const load = async () => {
      setError(null)
      setEncounters(null)
      setBeds(null)
      setTransfers(null)
      setActivity(null)

      if (meta.route === ROUTES.emergencyIntake) {
        setBeds(await fetchBedOccupancy(signal))
      } else if (meta.route === ROUTES.patientQueue) {
        setLoading(true)
        const [encRows, bundleRows] = await Promise.all([
          fetchEncounters({ activeOnly: false }, signal),
          fetchResourceBundles({}, signal).catch(() => []),
        ])
        setEncounters(encRows)
        setBundles(Array.isArray(bundleRows) ? bundleRows : [])
      } else if (meta.route === ROUTES.patientTransfers) {
        setLoading(true)
        setTransfers(await fetchTransfers(signal))
      } else if (meta.route === ROUTES.auditHistory) {
        setLoading(true)
        setActivity(await fetchActivity(signal))
      }
    }

    load()
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load hospital records right now.',
        )
      })
      .finally(() => {
        if (!signal.aborted) {
          setLoading(false)
        }
      })

    return () => controller.abort()
  }, [meta.route, reloadTick, refreshToken])

  const isIntake = meta.route === ROUTES.emergencyIntake

  return (
    <div className="dash-module-view">
      {error && !isIntake ? (
        <AlertBanner
          variant="error"
          title="Could not load records"
          message={error}
        />
      ) : null}

      {isIntake ? (
        <>
          <EmergencyIntakePanel
            departmentOptions={(beds ?? []).map((b) => b.department)}
            userRole={userRole}
            onRegistered={handleIntakeRegistered}
            onRequestBed={onManageBed}
            onAllocateBundle={onAllocateBundle}
          />
          <RecentlyRegisteredPatientsPanel
            refreshTrigger={reloadTick + refreshToken}
            onSelectPatient={(entry) => onSelectRecord(encounterToSearchItem(entry))}
          />
        </>
      ) : null}

      {loading &&
        meta.route !== ROUTES.admin &&
        meta.route !== ROUTES.adminApprovals &&
        meta.route !== ROUTES.adminRoles &&
        meta.route !== ROUTES.adminDepartments &&
        meta.route !== ROUTES.adminStaffAvailability &&
        meta.route !== ROUTES.adminReports &&
        meta.route !== ROUTES.bedManagement &&
        meta.route !== ROUTES.equipmentManagement &&
        meta.route !== ROUTES.staffManagement &&
        meta.route !== ROUTES.settings &&
        !encounters && !beds && !transfers && !activity ? (
        <section className="dash-panel" aria-live="polite">
          <p className="queue-empty">Loading hospital records&hellip;</p>
        </section>
      ) : null}

      {meta.route === ROUTES.admin ? (
        <AdminDashboardPanel
          userRole={userRole}
          refreshToken={refreshToken + reloadTick}
        />
      ) : null}

      {meta.route === ROUTES.adminApprovals ? (
        <AdminApprovalsPanel
          userRole={userRole}
          currentUserId={currentUserId}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
        />
      ) : null}

      {meta.route === ROUTES.adminRoles ? (
        <RolePermissionsPanel userRole={userRole} />
      ) : null}

      {meta.route === ROUTES.adminDepartments ? (
        <DepartmentManagementPanel
          userRole={userRole}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
        />
      ) : null}

      {meta.route === ROUTES.adminStaffAvailability ? (
        <StaffAvailabilityPanel
          userRole={userRole}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
        />
      ) : null}

      {meta.route === ROUTES.adminReports ? (
        <AdminReportsPanel userRole={userRole} />
      ) : null}

      {meta.route === ROUTES.settings && user && onUserUpdated ? (
        <AccountSettingsPanel user={user} onUserUpdated={onUserUpdated} />
      ) : null}

      {meta.route === ROUTES.bedManagement ? (
        <BedManagementWorkspace
          userRole={userRole}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
          onManageBed={onManageBed}
          onAllocateBundle={onAllocateBundle}
        />
      ) : null}

      {meta.route === ROUTES.equipmentManagement ? (
        <EquipmentManagementWorkspace
          userRole={userRole}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
        />
      ) : null}

      {meta.route === ROUTES.staffManagement ? (
        <StaffManagementWorkspace
          userRole={userRole}
          currentUserId={currentUserId}
          refreshToken={refreshToken + reloadTick}
          onDataChanged={onDataChanged}
        />
      ) : null}

      {encounters !== null && meta.route === ROUTES.patientQueue ? (
        <PatientQueuePanel
          encounters={encounters}
          searchQuery={searchQuery}
          userRole={userRole}
          bundles={bundles}
          onRefresh={handleRefresh}
          refreshing={loading}
          onSelectEncounter={(entry) =>
            onSelectRecord(encounterToSearchItem(entry))
          }
          onManageBed={onManageBed}
          onAllocateBundle={onAllocateBundle}
        />
      ) : null}

      {!loading && !error && transfers !== null ? (
        <TransfersPanel
          transfers={transfers}
          userRole={userRole}
          onChanged={handleRefresh}
        />
      ) : null}

      {!loading && !error && activity !== null ? (
        <ActivityPanel events={activity} />
      ) : null}
    </div>
  )
}
