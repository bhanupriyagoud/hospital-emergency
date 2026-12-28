import { LogOutIcon, MenuIcon } from '../Icons.tsx'
import type { RealtimeConnectionStatus } from '../../hooks/useRealtimeEvents.ts'
import type { SearchResultItem, UserPublic } from '../../types/api.ts'
import { HeaderSearch } from './HeaderSearch.tsx'

interface DashboardTopbarProps {
  title: string
  subtitle: string
  user: UserPublic
  searchQuery: string
  connectionStatus?: RealtimeConnectionStatus
  onSearchChange: (value: string) => void
  onSelectSearchResult: (item: SearchResultItem) => void
  onOpenMenu: () => void
  onLogout: () => void
}

const STATUS_LABELS: Record<RealtimeConnectionStatus, string> = {
  live: 'Live',
  connecting: 'Connecting',
  reconnecting: 'Reconnecting',
  offline: 'Offline',
}

export function DashboardTopbar({
  title,
  subtitle,
  user,
  searchQuery,
  connectionStatus = 'connecting',
  onSearchChange,
  onSelectSearchResult,
  onOpenMenu,
  onLogout,
}: DashboardTopbarProps) {
  return (
    <header className="dash-topbar">
      <div className="dash-topbar-left">
        <button
          type="button"
          className="dash-menu-btn"
          onClick={onOpenMenu}
          aria-label="Open navigation menu"
        >
          <MenuIcon size={20} />
        </button>

        <div className="dash-heading-group">
          <div className="dash-title-row">
            <h1 className="dash-page-title">{title}</h1>
            <span
              className={`rt-status-pill rt-status-pill--${connectionStatus}`}
              title={`Real-time updates: ${STATUS_LABELS[connectionStatus]}`}
              aria-live="polite"
            >
              <span className="rt-status-dot" aria-hidden="true" />
              {STATUS_LABELS[connectionStatus]}
            </span>
          </div>
          <p className="dash-page-subtitle">{subtitle}</p>
        </div>
      </div>

      <div className="dash-topbar-right">
        <HeaderSearch
          query={searchQuery}
          onQueryChange={onSearchChange}
          onSelectResult={onSelectSearchResult}
        />

        <div
          className="dash-topbar-user"
          title={`${user.email} (${user.role_label})`}
        >
          <span className="dash-topbar-avatar" aria-hidden="true">
            {user.full_name.charAt(0).toUpperCase()}
          </span>
          <span className="dash-topbar-user-meta">
            <span className="dash-topbar-name">{user.full_name}</span>
            <span
              className={`dash-topbar-role${user.role === 'administrator' ? ' dash-topbar-role--admin' : ''}`}
            >
              {user.role_label}
            </span>
          </span>
        </div>

        <button
          type="button"
          className="dash-topbar-logout"
          onClick={onLogout}
          aria-label="Sign out"
        >
          <LogOutIcon size={16} />
          <span>Logout</span>
        </button>
      </div>
    </header>
  )
}
