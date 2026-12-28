import type { AppRoute } from '../router/router.ts'
import { ROUTES } from '../router/router.ts'

export interface ModuleMetadata {
  route: AppRoute
  title: string
  subtitle: string
  plannedCapabilities: readonly string[]
}

export const SIDEBAR_MODULE_META: Record<AppRoute, ModuleMetadata> = {
  [ROUTES.login]: {
    route: ROUTES.login,
    title: 'Login',
    subtitle: 'Sign in to the hospital portal.',
    plannedCapabilities: [],
  },
  [ROUTES.register]: {
    route: ROUTES.register,
    title: 'Register',
    subtitle: 'Create a staff account.',
    plannedCapabilities: [],
  },
  [ROUTES.forgotPassword]: {
    route: ROUTES.forgotPassword,
    title: 'Forgot Password',
    subtitle: 'Recover account access.',
    plannedCapabilities: [],
  },
  [ROUTES.admin]: {
    route: ROUTES.admin,
    title: 'Admin Dashboard',
    subtitle: 'Hospital-wide governance, staff approvals, bed capacity, and audit oversight.',
    plannedCapabilities: [],
  },
  [ROUTES.adminApprovals]: {
    route: ROUTES.adminApprovals,
    title: 'Staff Approvals',
    subtitle: 'Review pending staff registrations, approve duty eligibility, or reject accounts.',
    plannedCapabilities: [],
  },
  [ROUTES.adminRoles]: {
    route: ROUTES.adminRoles,
    title: 'Role & Permission Management',
    subtitle: 'Configure module permissions for hospital staff roles.',
    plannedCapabilities: [],
  },
  [ROUTES.adminDepartments]: {
    route: ROUTES.adminDepartments,
    title: 'Department Management',
    subtitle: 'Create, edit, activate, or deactivate departments and inspect live capacity.',
    plannedCapabilities: [],
  },
  [ROUTES.adminStaffAvailability]: {
    route: ROUTES.adminStaffAvailability,
    title: 'Staff Availability',
    subtitle: 'Manage On Duty, Off Duty, and On Leave status and shift schedules by department.',
    plannedCapabilities: [],
  },
  [ROUTES.adminReports]: {
    route: ROUTES.adminReports,
    title: 'Reports & Analytics',
    subtitle: 'Generate live hospital reports with date filters and CSV export.',
    plannedCapabilities: [],
  },
  [ROUTES.dashboard]: {
    route: ROUTES.dashboard,
    title: 'Dashboard Overview',
    subtitle: 'Hospital emergency capacity, visits, and available resources.',
    plannedCapabilities: [],
  },
  [ROUTES.emergencyIntake]: {
    route: ROUTES.emergencyIntake,
    title: 'Emergency Intake',
    subtitle: 'Register incoming patients and assign triage priority.',
    plannedCapabilities: [],
  },
  [ROUTES.patientQueue]: {
    route: ROUTES.patientQueue,
    title: 'Patient Management',
    subtitle: 'Registered emergency patients ordered by triage priority.',
    plannedCapabilities: [],
  },
  [ROUTES.bedManagement]: {
    route: ROUTES.bedManagement,
    title: 'Bed Management',
    subtitle: 'Department bed capacity, occupancy, and patient waiting list.',
    plannedCapabilities: [],
  },
  [ROUTES.equipmentManagement]: {
    route: ROUTES.equipmentManagement,
    title: 'Equipment Management',
    subtitle: 'Medical equipment availability, requests, and maintenance tracking.',
    plannedCapabilities: [],
  },
  [ROUTES.staffManagement]: {
    route: ROUTES.staffManagement,
    title: 'Staff Management',
    subtitle: 'Hospital staff directory, approvals, and shift availability.',
    plannedCapabilities: [],
  },
  [ROUTES.patientTransfers]: {
    route: ROUTES.patientTransfers,
    title: 'Patient Transfers',
    subtitle: 'Incoming and outgoing patient transfer requests.',
    plannedCapabilities: [],
  },
  [ROUTES.auditHistory]: {
    route: ROUTES.auditHistory,
    title: 'Audit Logs',
    subtitle: 'Administrative and operational audit trail across hospital modules.',
    plannedCapabilities: [],
  },
  [ROUTES.settings]: {
    route: ROUTES.settings,
    title: 'Account Settings',
    subtitle: 'Hospital portal preferences and account details.',
    plannedCapabilities: [],
  },
}
