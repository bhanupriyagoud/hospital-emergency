import { HospitalLogo } from '../HospitalLogo.tsx'
import {
  ActivityIcon,
  ArrowLeftRightIcon,
  BedIcon,
  CheckCircleIcon,
  ClipboardPlusIcon,
  ClockIcon,
  CloseIcon,
  FileTextIcon,
  LayersIcon,
  LayoutDashboardIcon,
  ListOrderedIcon,
  LogOutIcon,
  SettingsIcon,
  ShieldCheckIcon,
  StethoscopeIcon,
  UsersIcon,
} from '../Icons.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES, useRouter } from '../../router/router.ts'
import type { AppRoute } from '../../router/router.ts'
import type { UserPublic } from '../../types/api.ts'

interface DashboardSidebarProps {
  user: UserPublic
  onLogout: () => void
  isOpen: boolean
  onClose: () => void
}

interface NavItem {
  to: AppRoute
  label: string
  Icon: typeof LayoutDashboardIcon
}

const NAV_ITEMS: readonly NavItem[] = [
  { to: ROUTES.admin, label: 'Admin Dashboard', Icon: LayoutDashboardIcon },
  { to: ROUTES.dashboard, label: 'Dashboard Overview', Icon: LayoutDashboardIcon },
  { to: ROUTES.emergencyIntake, label: 'Emergency Intake', Icon: ClipboardPlusIcon },
  { to: ROUTES.patientQueue, label: 'Patient Management', Icon: ListOrderedIcon },
  { to: ROUTES.bedManagement, label: 'Bed Management', Icon: BedIcon },
  { to: ROUTES.equipmentManagement, label: 'Equipment Management', Icon: StethoscopeIcon },
  { to: ROUTES.staffManagement, label: 'Staff Management', Icon: UsersIcon },
  { to: ROUTES.adminApprovals, label: 'Staff Approvals', Icon: CheckCircleIcon },
  { to: ROUTES.adminRoles, label: 'Role & Permission Management', Icon: ShieldCheckIcon },
  { to: ROUTES.adminDepartments, label: 'Department Management', Icon: LayersIcon },
  { to: ROUTES.adminStaffAvailability, label: 'Staff Availability', Icon: ClockIcon },
  { to: ROUTES.patientTransfers, label: 'Patient Transfers', Icon: ArrowLeftRightIcon },
  { to: ROUTES.adminReports, label: 'Reports & Analytics', Icon: FileTextIcon },
  { to: ROUTES.auditHistory, label: 'Audit Logs', Icon: ActivityIcon },
  { to: ROUTES.settings, label: 'Account Settings', Icon: SettingsIcon },
]

const ADMIN_ONLY_ROUTES = new Set<AppRoute>([
  ROUTES.admin,
  ROUTES.adminApprovals,
  ROUTES.adminRoles,
  ROUTES.adminDepartments,
  ROUTES.adminReports,
])

const AUDIT_ROLES = new Set([
  'administrator',
  'emergency_coordinator',
  'physician',
])

export function DashboardSidebar({
  user,
  onLogout,
  isOpen,
  onClose,
}: DashboardSidebarProps) {
  const { pathname } = useRouter()
  const visibleItems = NAV_ITEMS.filter((item) => {
    if (user.role === 'administrator' && item.to === ROUTES.dashboard) return false
    if (ADMIN_ONLY_ROUTES.has(item.to)) return user.role === 'administrator'
    if (item.to === ROUTES.auditHistory) return AUDIT_ROLES.has(user.role)
    return true
  })

  return (
    <>
      <div
        className={`dash-backdrop${isOpen ? ' dash-backdrop--open' : ''}`}
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        className={`dash-sidebar${isOpen ? ' dash-sidebar--open' : ''}`}
        aria-label="Dashboard navigation"
      >
        <div className="dash-sidebar-header">
          <div className="dash-brand">
            <HospitalLogo size="md" variant="dark" className="dash-brand-logo" />
            <div className="dash-brand-copy">
              <span className="dash-brand-name">MedCoord</span>
              <span className="dash-brand-sub">Emergency Command</span>
            </div>
          </div>

          <button
            type="button"
            className="dash-sidebar-close"
            onClick={onClose}
            aria-label="Close navigation menu"
          >
            <CloseIcon size={18} />
          </button>
        </div>

        <nav className="dash-nav" aria-label="Main modules">
          <p className="dash-nav-label">Hospital Operations</p>
          <ul className="dash-nav-list">
            {visibleItems.map(({ to, label, Icon }) => {
              const isActive = pathname === to
              return (
                <li key={to}>
                  <Link
                    to={to}
                    title={label}
                    className={`dash-nav-link${isActive ? ' dash-nav-link--active' : ''}`}
                    aria-current={isActive ? 'page' : undefined}
                    onClick={onClose}
                  >
                    <Icon size={17} className="dash-nav-icon" />
                    <span>{label}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>

        <div className="dash-sidebar-footer">
          <div className="dash-user-card">
            <div className="dash-user-avatar" aria-hidden="true">
              {user.full_name.charAt(0).toUpperCase()}
            </div>
            <div className="dash-user-info">
              <span className="dash-user-name">{user.full_name}</span>
              <span className="dash-user-role">{user.role_label}</span>
            </div>
          </div>

          <button
            type="button"
            className="dash-logout-btn"
            onClick={onLogout}
          >
            <LogOutIcon size={17} />
            <span>Logout</span>
          </button>
        </div>
      </aside>
    </>
  )
}
