import { apiRequest } from './api.ts'
import type {
  CaseStatus,
  EncounterResponse,
  EncounterUpdatePayload,
  PatientEncounterCreatePayload,
  PatientEncounterCreateResponse,
  PatientResponse,
  PriorityLevel,
  RecentEncountersPageResponse,
  SearchResponse,
} from '../types/api.ts'

export function registerPatientEncounter(
  payload: PatientEncounterCreatePayload,
): Promise<PatientEncounterCreateResponse> {
  return apiRequest<PatientEncounterCreateResponse>('/encounters', {
    method: 'POST',
    body: payload,
  })
}

export interface EncounterQueryParams {
  priority?: PriorityLevel
  department?: string
  status?: CaseStatus
  query?: string
  activeOnly?: boolean
}

export function fetchEncounters(
  params: EncounterQueryParams = {},
  signal?: AbortSignal,
): Promise<EncounterResponse[]> {
  const search = new URLSearchParams()
  if (params.priority) search.set('priority', params.priority)
  if (params.department?.trim()) search.set('department', params.department.trim())
  if (params.status) search.set('status', params.status)
  if (params.query?.trim()) search.set('q', params.query.trim())
  if (params.activeOnly === false) search.set('active_only', 'false')
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<EncounterResponse[]>(`/encounters${suffix}`, { signal })
}

export function fetchPatients(
  query?: string,
  signal?: AbortSignal,
): Promise<PatientResponse[]> {
  const suffix = query?.trim()
    ? `?q=${encodeURIComponent(query.trim())}`
    : ''
  return apiRequest<PatientResponse[]>(`/patients${suffix}`, { signal })
}

export function fetchRecentEncounters(
  params: { query?: string; page?: number; pageSize?: number } = {},
  signal?: AbortSignal,
): Promise<RecentEncountersPageResponse> {
  const search = new URLSearchParams()
  if (params.query?.trim()) search.set('q', params.query.trim())
  if (params.page) search.set('page', String(params.page))
  if (params.pageSize) search.set('page_size', String(params.pageSize))
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<RecentEncountersPageResponse>(`/encounters/recent${suffix}`, {
    signal,
  })
}

export function fetchEncounterById(
  encounterId: string,
  signal?: AbortSignal,
): Promise<EncounterResponse> {
  return apiRequest<EncounterResponse>(`/encounters/${encodeURIComponent(encounterId)}`, {
    signal,
  })
}

export function updateEncounterVersioned(
  encounterId: string,
  payload: EncounterUpdatePayload,
): Promise<EncounterResponse> {
  return apiRequest<EncounterResponse>(
    `/encounters/${encodeURIComponent(encounterId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function searchRecords(
  query: string,
  signal?: AbortSignal,
): Promise<SearchResponse> {
  const encoded = encodeURIComponent(query.trim())
  return apiRequest<SearchResponse>(`/search?q=${encoded}&limit=12`, { signal })
}
