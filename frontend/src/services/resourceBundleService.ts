import type {
  ExpireOverdueBundlesResponse,
  HospitalRole,
  ResourceBundleHoldRequest,
  ResourceBundleResponse,
  ResourceHoldStatus,
} from '../types/api.ts'
import { apiRequest } from './api.ts'

export const BUNDLE_ALLOCATION_ROLES: ReadonlySet<HospitalRole> = new Set([
  'administrator',
  'emergency_coordinator',
  'physician',
  'triage_nurse',
])

export function canAllocateBundles(role: HospitalRole | undefined): boolean {
  return role !== undefined && BUNDLE_ALLOCATION_ROLES.has(role)
}

export function holdResourceBundle(
  payload: ResourceBundleHoldRequest,
): Promise<ResourceBundleResponse> {
  return apiRequest<ResourceBundleResponse>('/resource-bundles/hold', {
    method: 'POST',
    body: payload,
  })
}

export function fetchResourceBundles(
  params: { encounter_id?: string; status?: ResourceHoldStatus } = {},
  signal?: AbortSignal,
): Promise<ResourceBundleResponse[]> {
  const query = new URLSearchParams()
  if (params.encounter_id) query.set('encounter_id', params.encounter_id)
  if (params.status) query.set('status', params.status)
  const suffix = query.toString()
  return apiRequest<ResourceBundleResponse[]>(
    `/resource-bundles${suffix ? `?${suffix}` : ''}`,
    { signal },
  )
}

export function fetchResourceBundleById(
  bundleId: string,
  signal?: AbortSignal,
): Promise<ResourceBundleResponse> {
  return apiRequest<ResourceBundleResponse>(
    `/resource-bundles/${encodeURIComponent(bundleId)}`,
    { signal },
  )
}

export function confirmResourceBundle(
  bundleId: string,
): Promise<ResourceBundleResponse> {
  return apiRequest<ResourceBundleResponse>(
    `/resource-bundles/${encodeURIComponent(bundleId)}/confirm`,
    { method: 'POST' },
  )
}

export function cancelResourceBundle(
  bundleId: string,
): Promise<ResourceBundleResponse> {
  return apiRequest<ResourceBundleResponse>(
    `/resource-bundles/${encodeURIComponent(bundleId)}/cancel`,
    { method: 'POST' },
  )
}

export function expireOverdueResourceBundles(): Promise<ExpireOverdueBundlesResponse> {
  return apiRequest<ExpireOverdueBundlesResponse>(
    '/resource-bundles/expire-overdue',
    { method: 'POST' },
  )
}

export interface ActiveResourceMaps {
  byEncounterId: Map<string, ResourceBundleResponse>
  byBedId: Map<string, ResourceBundleResponse>
  byEquipmentId: Map<string, ResourceBundleResponse>
  byStaffId: Map<string, ResourceBundleResponse>
}

/**
 * Derive live lookup maps directly from backend ResourceBundle responses.
 * Active reservations include HELD and CONFIRMED bundles with is_active items.
 * For encounter display, prioritizes HELD > CONFIRMED > latest history row.
 */
export function buildActiveResourceMaps(
  bundles: readonly ResourceBundleResponse[],
): ActiveResourceMaps {
  const byEncounterId = new Map<string, ResourceBundleResponse>()
  const byBedId = new Map<string, ResourceBundleResponse>()
  const byEquipmentId = new Map<string, ResourceBundleResponse>()
  const byStaffId = new Map<string, ResourceBundleResponse>()

  const priority = (status: ResourceHoldStatus): number => {
    if (status === 'held') return 3
    if (status === 'confirmed') return 2
    if (status === 'requested') return 1
    return 0
  }

  for (const bundle of bundles) {
    const existing = byEncounterId.get(bundle.encounter_id)
    if (!existing || priority(bundle.status) > priority(existing.status)) {
      byEncounterId.set(bundle.encounter_id, bundle)
    }

    if (bundle.status !== 'held' && bundle.status !== 'confirmed') {
      continue
    }

    for (const item of bundle.items) {
      if (!item.is_active) continue
      if (item.resource_type === 'bed') {
        byBedId.set(item.resource_id, bundle)
      } else if (item.resource_type === 'equipment') {
        byEquipmentId.set(item.resource_id, bundle)
      } else if (item.resource_type === 'staff') {
        byStaffId.set(item.resource_id, bundle)
      }
    }
  }

  return { byEncounterId, byBedId, byEquipmentId, byStaffId }
}

export function formatBundleStatusLabel(status: ResourceHoldStatus): string {
  switch (status) {
    case 'held':
      return 'HELD'
    case 'confirmed':
      return 'CONFIRMED'
    case 'expired':
      return 'EXPIRED'
    case 'cancelled':
      return 'CANCELLED'
    case 'requested':
      return 'REQUESTED'
    default:
      return String(status).toUpperCase()
  }
}
