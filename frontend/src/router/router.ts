import { createContext, useContext } from 'react'

export const ROUTES = {
  login: '/login',
  register: '/register',
  forgotPassword: '/forgot-password',
  admin: '/admin',
  adminApprovals: '/admin/approvals',
  adminRoles: '/admin/roles',
  adminDepartments: '/admin/departments',
  adminStaffAvailability: '/admin/staff-availability',
  adminReports: '/admin/reports',
  dashboard: '/dashboard',
  emergencyIntake: '/emergency-intake',
  patientQueue: '/patient-queue',
  bedManagement: '/bed-management',
  equipmentManagement: '/equipment-management',
  staffManagement: '/staff-management',
  patientTransfers: '/patient-transfers',
  auditHistory: '/audit-history',
  settings: '/settings',
} as const

export type AppRoute = (typeof ROUTES)[keyof typeof ROUTES]

export const DASHBOARD_ROUTES: readonly AppRoute[] = [
  ROUTES.admin,
  ROUTES.adminApprovals,
  ROUTES.adminRoles,
  ROUTES.adminDepartments,
  ROUTES.adminStaffAvailability,
  ROUTES.adminReports,
  ROUTES.dashboard,
  ROUTES.emergencyIntake,
  ROUTES.patientQueue,
  ROUTES.bedManagement,
  ROUTES.equipmentManagement,
  ROUTES.staffManagement,
  ROUTES.patientTransfers,
  ROUTES.auditHistory,
  ROUTES.settings,
]

export function isDashboardRoute(pathname: string): pathname is AppRoute {
  return (DASHBOARD_ROUTES as readonly string[]).includes(pathname)
}

export interface RouterContextValue {
  pathname: string
  navigate: (to: AppRoute, options?: { replace?: boolean }) => void
}

export const RouterContext = createContext<RouterContextValue | null>(null)

export function useRouter(): RouterContextValue {
  const context = useContext(RouterContext)
  if (!context) {
    throw new Error('useRouter must be used inside RouterProvider')
  }
  return context
}
