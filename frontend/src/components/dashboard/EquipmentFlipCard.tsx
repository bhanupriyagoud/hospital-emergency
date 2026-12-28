import { useState } from 'react'
import type { EquipmentDeviceResponse, EquipmentStatus } from '../../types/api.ts'

interface EquipmentFlipCardProps {
  device: EquipmentDeviceResponse
  isAdmin: boolean
  canOperate: boolean
  reservedBundleCode?: string | null
  reservedBundleStatus?: string | null
  onDetails: (deviceId: string) => void
  onEdit: (device: EquipmentDeviceResponse) => void
  onAssign: (device: EquipmentDeviceResponse) => void
  onReturn: (device: EquipmentDeviceResponse) => void
  onInspect: (device: EquipmentDeviceResponse) => void
  onMaintenance: (device: EquipmentDeviceResponse) => void
}

const FALLBACK_IMAGE_MAP: Record<string, string> = {
  ventilators: '/images/equipment/ventilator.jpg',
  'cardiac monitors': '/images/equipment/cardiac-monitor.jpg',
  'patient monitors': '/images/equipment/cardiac-monitor.jpg',
  defibrillators: '/images/equipment/defibrillator.jpg',
  'ecg machines': '/images/equipment/ecg-machine.jpg',
  'oxygen cylinders': '/images/equipment/oxygen-cylinder.jpg',
  'infusion pumps': '/images/equipment/infusion-pump.jpg',
  'suction machines': '/images/equipment/suction-machine.jpg',
  'patient stretchers': '/images/equipment/patient-stretcher.jpg',
  stretchers: '/images/equipment/patient-stretcher.jpg',
  wheelchairs: '/images/equipment/wheelchair.jpg',
  'portable ultrasound machines': '/images/equipment/portable-ultrasound.jpg',
  nebulizers: '/images/equipment/nebulizer.jpg',
  'pulse oximeters': '/images/equipment/pulse-oximeter.jpg',
}

function getStatusBadgeLabel(status: EquipmentStatus, fallback: string): string {
  switch (status) {
    case 'available':
      return 'Available'
    case 'in_use':
      return 'In Use'
    case 'reserved':
      return 'Reserved'
    case 'under_maintenance':
      return 'Under Maintenance'
    case 'pending_inspection':
      return 'Pending Inspection'
    case 'unavailable':
      return 'Out of Service'
    default:
      return fallback
  }
}

function resolveImage(device: EquipmentDeviceResponse): string {
  if (device.image_url?.trim()) return device.image_url.trim()
  const key = device.category.trim().toLowerCase()
  return FALLBACK_IMAGE_MAP[key] ?? '/images/equipment/cardiac-monitor.jpg'
}

export function EquipmentFlipCard({
  device,
  isAdmin,
  canOperate,
  reservedBundleCode,
  reservedBundleStatus,
  onDetails,
  onEdit,
  onAssign,
  onReturn,
  onInspect,
  onMaintenance,
}: EquipmentFlipCardProps) {
  const [flipped, setFlipped] = useState(false)
  const [imgFailed, setImgFailed] = useState(false)
  const badgeLabel = getStatusBadgeLabel(device.status, device.status_label)
  const imageSrc = resolveImage(device)

  return (
    <article
      className={`eq-flip-card${flipped ? ' is-flipped' : ''}`}
      aria-label={`${device.name} (${device.equipment_code})`}
    >
      <div className="eq-flip-inner">
        {/* FRONT SIDE */}
        <div
          className={`eq-flip-face eq-flip-front eq-flip-front--${device.status}`}
          role="button"
          tabIndex={0}
          aria-expanded={flipped}
          onClick={() => setFlipped(true)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault()
              setFlipped((prev) => !prev)
            }
          }}
        >
          <div className="eq-flip-img-wrap">
            {!imgFailed ? (
              <img
                src={imageSrc}
                alt={`${device.name} — ${device.category}`}
                className="eq-flip-img"
                loading="lazy"
                onError={() => setImgFailed(true)}
              />
            ) : (
              <div className="eq-flip-img-fallback">{device.category}</div>
            )}
            <span className={`eq-status-badge eq-status-badge--${device.status}`}>
              {badgeLabel}
            </span>
          </div>

          <div className="eq-flip-front-body">
            <p className="eq-flip-cat">{device.category}</p>
            <h3 className="eq-flip-title">{device.name}</h3>
            <div className="eq-flip-front-meta">
              <span className="eq-device-code">{device.equipment_code}</span>
              <span className="eq-flip-hint">Hover / Tap for Details &#x21bb;</span>
            </div>
            {device.maintenance_overdue ? (
              <span className="eq-device-overdue">
                Maintenance overdue ({device.maintenance_due_date})
              </span>
            ) : null}
            {reservedBundleCode ? (
              <p className="eq-reserved-note">
                {reservedBundleStatus === 'confirmed' ? 'Bundle Assigned' : 'Held in Bundle'}:{' '}
                {reservedBundleCode}
              </p>
            ) : null}
          </div>
        </div>

        {/* BACK SIDE */}
        <div className={`eq-flip-face eq-flip-back eq-flip-back--${device.status}`}>
          <div className="eq-flip-back-head">
            <div>
              <span className="eq-device-code">{device.equipment_code}</span>
              <h3 className="eq-flip-back-title">{device.name}</h3>
            </div>
            <button
              type="button"
              className="eq-flip-close-btn"
              aria-label="Flip back to front"
              onClick={() => setFlipped(false)}
            >
              &#x21b6;
            </button>
          </div>

          <dl className="eq-flip-specs">
            <div>
              <dt>Department</dt>
              <dd>{device.department}</dd>
            </div>
            <div>
              <dt>Maintenance</dt>
              <dd className={device.maintenance_overdue ? 'eq-text-danger' : ''}>
                {device.maintenance_status_label}
              </dd>
            </div>
            <div>
              <dt>Last Maint.</dt>
              <dd>{device.last_maintenance_date ?? 'Not recorded'}</dd>
            </div>
            <div>
              <dt>Location</dt>
              <dd>{device.location}</dd>
            </div>
          </dl>

          <div className="eq-qty-strip" aria-label="Category live quantities">
            <div className="eq-qty-cell">
              <span className="eq-qty-val">{device.total_quantity}</span>
              <span className="eq-qty-lbl">Total</span>
            </div>
            <div className="eq-qty-cell eq-qty-cell--avail">
              <span className="eq-qty-val">{device.available_quantity}</span>
              <span className="eq-qty-lbl">Available</span>
            </div>
            <div className="eq-qty-cell eq-qty-cell--used">
              <span className="eq-qty-val">{device.in_use_quantity}</span>
              <span className="eq-qty-lbl">In Use</span>
            </div>
          </div>

          <p className="eq-flip-desc">
            {device.usage_description ??
              'Reusable hospital medical device tracked for emergency care readiness.'}
          </p>

          <div
            className="eq-card-actions"
            onClick={(e) => e.stopPropagation()}
          >
            <button type="button" className="eq-card-btn" onClick={() => onDetails(device.id)}>
              History
            </button>
            {isAdmin ? (
              <button type="button" className="eq-card-btn" onClick={() => onEdit(device)}>
                Edit
              </button>
            ) : null}
            {canOperate &&
            (device.status === 'available' ||
              (device.status === 'reserved' && !reservedBundleCode)) ? (
              <button
                type="button"
                className="eq-card-btn eq-card-btn--primary"
                onClick={() => onAssign(device)}
              >
                Assign
              </button>
            ) : null}
            {canOperate && device.status === 'in_use' ? (
              <button
                type="button"
                className="eq-card-btn eq-card-btn--primary"
                onClick={() => onReturn(device)}
              >
                Release
              </button>
            ) : null}
            {canOperate && device.status === 'pending_inspection' ? (
              <button
                type="button"
                className="eq-card-btn eq-card-btn--primary"
                onClick={() => onInspect(device)}
              >
                Inspect
              </button>
            ) : null}
            {canOperate ? (
              <button type="button" className="eq-card-btn" onClick={() => onMaintenance(device)}>
                Maint.
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </article>
  )
}
