import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { RouterContext, ROUTES } from './router.ts'
import type { AppRoute } from './router.ts'

const VALID_ROUTES = new Set<string>(Object.values(ROUTES))

function normalizePath(rawPath: string): AppRoute {
  const cleaned = rawPath.replace(/\/+$/, '') || '/'
  if (VALID_ROUTES.has(cleaned)) {
    return cleaned as AppRoute
  }
  return ROUTES.login
}

export function RouterProvider({ children }: { children: ReactNode }) {
  const [pathname, setPathname] = useState<string>(() =>
    normalizePath(window.location.pathname),
  )

  useEffect(() => {
    const normalized = normalizePath(window.location.pathname)
    if (window.location.pathname !== normalized) {
      window.history.replaceState(null, '', normalized)
    }

    const handlePopState = () => {
      setPathname(normalizePath(window.location.pathname))
    }

    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const navigate = useCallback(
    (to: AppRoute, options?: { replace?: boolean }) => {
      if (window.location.pathname === to) {
        setPathname(to)
        return
      }
      if (options?.replace) {
        window.history.replaceState(null, '', to)
      } else {
        window.history.pushState(null, '', to)
      }
      setPathname(to)
      window.scrollTo({ top: 0 })
    },
    [],
  )

  const value = useMemo(() => ({ pathname, navigate }), [pathname, navigate])

  return (
    <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
  )
}
