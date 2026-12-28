import { useCallback, useEffect, useState } from 'react'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage.tsx'
import { LoginPage } from './pages/LoginPage.tsx'
import { RegisterPage } from './pages/RegisterPage.tsx'
import { ChangePasswordPage } from './pages/ChangePasswordPage.tsx'
import { DashboardPage } from './pages/DashboardPage.tsx'
import { isDashboardRoute, ROUTES, useRouter } from './router/router.ts'
import { setUnauthorizedHandler } from './services/api.ts'
import { fetchCurrentSession, logoutRequest } from './services/authService.ts'
import type { AuthSessionResponse, UserPublic } from './types/api.ts'
import './styles/auth.css'

export interface LoginBannerNotice {
  variant: 'notice' | 'warning' | 'error'
  title: string
  message: string
}

export default function App() {
  const { pathname, navigate } = useRouter()
  const [session, setSession] = useState<AuthSessionResponse | null>(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [loginNotice, setLoginNotice] = useState<LoginBannerNotice | null>(null)

  const onDashboardRoute = isDashboardRoute(pathname)

  const handleSessionExpired = useCallback(() => {
    setSession(null)
    setLoginNotice({
      variant: 'warning',
      title: 'Session expired',
      message: 'Please sign in again to continue accessing the command portal.',
    })
    navigate(ROUTES.login, { replace: true })
  }, [navigate])

  useEffect(() => {
    setUnauthorizedHandler(handleSessionExpired)
    return () => setUnauthorizedHandler(null)
  }, [handleSessionExpired])

  useEffect(() => {
    const controller = new AbortController()
    fetchCurrentSession(controller.signal)
      .then((activeSession) => {
        setSession(activeSession)
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setSession(null)
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setCheckingSession(false)
        }
      })

    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!checkingSession && onDashboardRoute && !session) {
      navigate(ROUTES.login, { replace: true })
    }
  }, [checkingSession, onDashboardRoute, session, navigate])

  const handleAuthenticated = (nextSession: AuthSessionResponse) => {
    setLoginNotice(null)
    setSession(nextSession)
    const target = isDashboardRoute(nextSession.default_route)
      ? nextSession.default_route
      : ROUTES.dashboard
    navigate(target, { replace: true })
  }

  const handleRegistered = (email: string) => {
    setLoginNotice({
      variant: 'notice',
      title: 'Account created',
      message: `Your account (${email}) is ready. Sign in below with your credentials.`,
    })
    navigate(ROUTES.login)
  }

  const handleLogout = async () => {
    try {
      await logoutRequest()
    } catch {
      // Clear local session state even if server cookie was already expired.
    } finally {
      setSession(null)
      setLoginNotice(null)
      navigate(ROUTES.login, { replace: true })
    }
  }

  const handleUserUpdated = (updated: UserPublic) => {
    setSession((prev) => (prev ? { ...prev, user: updated } : null))
  }

  if (onDashboardRoute) {
    if (checkingSession) {
      return (
        <div
          style={{
            minHeight: '100svh',
            display: 'grid',
            placeItems: 'center',
            color: '#073b4c',
            fontWeight: 600,
          }}
        >
          Verifying session&hellip;
        </div>
      )
    }
    if (!session) {
      return null
    }
    if (session.user.must_change_password) {
      return (
        <ChangePasswordPage
          user={session.user}
          onChanged={(updated) => {
            setSession((prev) => (prev ? { ...prev, user: updated } : null))
            const target = isDashboardRoute(
              updated.role === 'administrator' ? ROUTES.admin : ROUTES.dashboard,
            )
              ? updated.role === 'administrator'
                ? ROUTES.admin
                : ROUTES.dashboard
              : ROUTES.dashboard
            navigate(target, { replace: true })
          }}
          onLogout={handleLogout}
        />
      )
    }
    return (
      <DashboardPage
        user={session.user}
        onLogout={handleLogout}
        onUserUpdated={handleUserUpdated}
      />
    )
  }

  switch (pathname) {
    case ROUTES.register:
      return <RegisterPage onRegistered={handleRegistered} />
    case ROUTES.forgotPassword:
      return <ForgotPasswordPage />
    case ROUTES.login:
    default:
      return (
        <LoginPage
          onAuthenticated={handleAuthenticated}
          initialNotice={loginNotice}
        />
      )
  }
}
