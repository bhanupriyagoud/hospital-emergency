import type { ReactNode } from 'react'
import { BrandMark } from './BrandMark.tsx'
import { KeyIcon, LoginIcon, UserPlusIcon } from './Icons.tsx'
import { Link } from '../router/Link.tsx'
import { ROUTES, useRouter } from '../router/router.ts'

interface AuthLayoutProps {
  eyebrow: string
  title: string
  description: string
  children: ReactNode
  footer?: ReactNode
}

const PORTAL_LINKS = [
  { to: ROUTES.login, label: 'Sign In', Icon: LoginIcon },
  { to: ROUTES.register, label: 'Register Account', Icon: UserPlusIcon },
  { to: ROUTES.forgotPassword, label: 'Reset Password', Icon: KeyIcon },
] as const

const PLATFORM_AREAS = [
  'Emergency Bed & ICU Allocation',
  'Ambulance Dispatch Coordination',
  'On-Call Clinical Staff Roster',
  'Critical Supplies Tracking',
] as const

export function AuthLayout({
  eyebrow,
  title,
  description,
  children,
  footer,
}: AuthLayoutProps) {
  const { pathname } = useRouter()

  return (
    <div className="auth-shell">
      <aside className="auth-sidebar" aria-label="Portal branding and navigation">
        <div className="auth-sidebar-top">
          <BrandMark />

          <nav aria-label="Authentication pages">
            <p className="sidebar-section-label">Access Portal</p>
            <div className="sidebar-nav">
              {PORTAL_LINKS.map(({ to, label, Icon }) => (
                <Link
                  key={to}
                  to={to}
                  className="sidebar-nav-link"
                  aria-current={pathname === to ? 'page' : undefined}
                >
                  <Icon />
                  <span>{label}</span>
                </Link>
              ))}
            </div>
          </nav>

          <div className="sidebar-scope">
            <p className="sidebar-section-label">Hospital Operations</p>
            <ul className="sidebar-scope-list">
              {PLATFORM_AREAS.map((area) => (
                <li key={area} className="sidebar-scope-item">
                  <span className="sidebar-scope-dot" aria-hidden="true" />
                  <span>{area}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="sidebar-footer">
          Authorized hospital personnel only.
          <br />
          MedCoord Hospital Operations Command Centre
        </div>
      </aside>

      <main className="auth-main">
        <div className="auth-content" key={pathname}>
          <section className="auth-card" aria-labelledby="auth-page-title">
            <header className="auth-card-header">
              <span className="auth-eyebrow">{eyebrow}</span>
              <h1 id="auth-page-title" className="auth-title">
                {title}
              </h1>
              <p className="auth-description">{description}</p>
            </header>

            {children}

            {footer ? <div className="auth-footer-links">{footer}</div> : null}
          </section>
        </div>
      </main>
    </div>
  )
}
