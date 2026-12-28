import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from '../services/api.ts'

export type RealtimeConnectionStatus =
  | 'connecting'
  | 'live'
  | 'reconnecting'
  | 'offline'

interface RealtimeEnvelope {
  event_id?: string
  event_type?: string
  aggregate_id?: string
  aggregate_version?: number | null
  department?: string | null
  timestamp?: string
}

const KNOWN_EVENT_TYPES = [
  'encounter.registered',
  'encounter.priority_changed',
  'encounter.status_changed',
  'bundle.held',
  'bundle.confirmed',
  'bundle.cancelled',
  'bundle.expired',
  'bed.assigned',
  'bed.released',
  'waiting_list.added',
  'transfer.completed',
  'transfer.failed',
  'resync.required',
] as const

const MAX_SEEN_IDS = 500

interface UseRealtimeEventsOptions {
  enabled: boolean
  onEventRefresh: (eventType: string) => void
  onSnapshotRecover: () => void
}

/**
 * Authenticated SSE subscriber with:
 * - StrictMode-safe deferred connect (avoids leaking duplicate sockets in dev)
 * - Immediate socket cleanup on `pagehide` / `beforeunload`
 * - Tab visibility pause/resume (prevents exhausting Chrome's 6-connection HTTP/1.1 limit)
 * - Automatic exponential backoff reconnect & Last-Event-ID replay
 * - Client-side event deduplication & stale-version protection
 */
export function useRealtimeEvents({
  enabled,
  onEventRefresh,
  onSnapshotRecover,
}: UseRealtimeEventsOptions): RealtimeConnectionStatus {
  const [status, setStatus] = useState<RealtimeConnectionStatus>(
    enabled ? 'connecting' : 'offline',
  )
  const lastEventIdRef = useRef<string | null>(null)
  const seenIdsRef = useRef<Set<string>>(new Set())
  const latestVersionByAggregateRef = useRef<Map<string, number>>(new Map())
  const onEventRefreshRef = useRef(onEventRefresh)
  const onSnapshotRecoverRef = useRef(onSnapshotRecover)
  const needsRecoveryAfterDisconnectRef = useRef(false)

  useEffect(() => {
    onEventRefreshRef.current = onEventRefresh
    onSnapshotRecoverRef.current = onSnapshotRecover
  }, [onEventRefresh, onSnapshotRecover])

  useEffect(() => {
    if (!enabled) return

    let closed = false
    let source: EventSource | null = null
    let connectTimer: number | null = null
    let retryTimer: number | null = null
    let retryAttempt = 0
    let debounceTimer: number | null = null

    const closeSource = () => {
      if (source !== null) {
        source.close()
        source = null
      }
    }

    const scheduleRefresh = (eventType: string, isRecovery = false) => {
      if (debounceTimer !== null) {
        window.clearTimeout(debounceTimer)
      }
      debounceTimer = window.setTimeout(() => {
        debounceTimer = null
        if (isRecovery) {
          onSnapshotRecoverRef.current()
        } else {
          onEventRefreshRef.current(eventType)
        }
      }, 200)
    }

    const rememberEventId = (id: string) => {
      const seen = seenIdsRef.current
      if (seen.size >= MAX_SEEN_IDS) {
        const first = seen.values().next().value
        if (first) seen.delete(first)
      }
      seen.add(id)
    }

    const handleIncoming = (eventName: string, raw: MessageEvent<string>) => {
      let parsed: RealtimeEnvelope = {}
      try {
        parsed = JSON.parse(raw.data) as RealtimeEnvelope
      } catch {
        scheduleRefresh(eventName, true)
        return
      }

      const eventId = raw.lastEventId || parsed.event_id
      if (eventId) {
        if (seenIdsRef.current.has(eventId)) {
          return
        }
        rememberEventId(eventId)
        lastEventIdRef.current = eventId
      }

      if (eventName === 'resync.required') {
        scheduleRefresh(eventName, true)
        return
      }

      // Prevent older events for the same aggregate from overwriting newer state.
      if (parsed.aggregate_id && typeof parsed.aggregate_version === 'number') {
        const prevVer = latestVersionByAggregateRef.current.get(parsed.aggregate_id)
        if (prevVer !== undefined && parsed.aggregate_version < prevVer) {
          return
        }
        latestVersionByAggregateRef.current.set(
          parsed.aggregate_id,
          parsed.aggregate_version,
        )
      }

      scheduleRefresh(eventName, false)
    }

    const connect = () => {
      if (closed || document.hidden) return
      closeSource()
      const params = new URLSearchParams()
      if (lastEventIdRef.current) {
        params.set('last_event_id', lastEventIdRef.current)
      }
      const query = params.toString()
      const url = `${API_BASE_URL}/events/stream${query ? `?${query}` : ''}`
      source = new EventSource(url, { withCredentials: true })

      source.addEventListener('connected', () => {
        if (closed) return
        const shouldRecover = needsRecoveryAfterDisconnectRef.current
        needsRecoveryAfterDisconnectRef.current = false
        retryAttempt = 0
        setStatus('live')
        if (shouldRecover) {
          scheduleRefresh('reconnected', true)
        }
      })

      for (const type of KNOWN_EVENT_TYPES) {
        source.addEventListener(type, (ev) =>
          handleIncoming(type, ev as MessageEvent<string>),
        )
      }

      source.onerror = () => {
        if (closed) return
        closeSource()
        needsRecoveryAfterDisconnectRef.current = true
        setStatus('reconnecting')
        retryAttempt += 1
        const delayMs = Math.min(2000 * 2 ** (retryAttempt - 1), 30_000)
        if (retryTimer !== null) window.clearTimeout(retryTimer)
        retryTimer = window.setTimeout(connect, delayMs)
      }
    }

    const handleVisibilityChange = () => {
      if (closed) return
      if (document.hidden) {
        // Release the HTTP/1.1 connection immediately for inactive tabs.
        if (retryTimer !== null) {
          window.clearTimeout(retryTimer)
          retryTimer = null
        }
        closeSource()
        needsRecoveryAfterDisconnectRef.current = true
      } else {
        connect()
      }
    }

    const handlePageHide = () => {
      closed = true
      if (connectTimer !== null) window.clearTimeout(connectTimer)
      if (retryTimer !== null) window.clearTimeout(retryTimer)
      if (debounceTimer !== null) window.clearTimeout(debounceTimer)
      closeSource()
    }

    // Defer by 1 tick so React StrictMode's instant unmount cancels before opening a socket.
    connectTimer = window.setTimeout(connect, 0)
    document.addEventListener('visibilitychange', handleVisibilityChange)
    window.addEventListener('pagehide', handlePageHide)
    window.addEventListener('beforeunload', handlePageHide)

    return () => {
      closed = true
      if (connectTimer !== null) window.clearTimeout(connectTimer)
      if (retryTimer !== null) window.clearTimeout(retryTimer)
      if (debounceTimer !== null) window.clearTimeout(debounceTimer)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      window.removeEventListener('pagehide', handlePageHide)
      window.removeEventListener('beforeunload', handlePageHide)
      closeSource()
    }
  }, [enabled])

  return enabled ? status : 'offline'
}
