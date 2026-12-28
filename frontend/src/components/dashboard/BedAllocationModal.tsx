import { useCallback, useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import {
  confirmBedHold,
  markBedNotRequired,
  placeBedHold,
  releaseBed,
  requestBedAvailability,
} from '../../services/bedService.ts'
import type {
  BedDecisionResponse,
  BedHoldResponse,
  EncounterResponse,
} from '../../types/api.ts'

interface BedAllocationModalProps {
  encounter: EncounterResponse | null
  onClose: () => void
  onChanged: () => void
}

function formatRemaining(expiresAtIso: string, nowMs: number): string {
  const diffSec = Math.max(0, Math.floor((new Date(expiresAtIso).getTime() - nowMs) / 1000))
  const mins = Math.floor(diffSec / 60)
  const secs = diffSec % 60
  return `${mins}:${String(secs).padStart(2, '0')}`
}

export function BedAllocationModal({
  encounter,
  onClose,
  onChanged,
}: BedAllocationModalProps) {
  const [decision, setDecision] = useState<BedDecisionResponse | null>(null)
  const [activeHold, setActiveHold] = useState<BedHoldResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [nowMs, setNowMs] = useState(() => Date.now())

  const runCheck = useCallback(async (encounterId: string) => {
    setBusy(true)
    setError(null)
    try {
      const res = await requestBedAvailability(encounterId)
      setDecision(res)
      setActiveHold(res.active_hold)
      setStatusMessage(res.message)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to check bed availability.')
    } finally {
      setBusy(false)
    }
  }, [onChanged])

  useEffect(() => {
    if (!encounter) return
    const timer = window.setTimeout(() => {
      void runCheck(encounter.id)
    }, 0)
    return () => window.clearTimeout(timer)
  }, [encounter, runCheck])

  useEffect(() => {
    if (!activeHold) return
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [activeHold])

  if (!encounter) return null

  const handleHoldBed = async (bedId: string) => {
    setBusy(true)
    setError(null)
    try {
      const hold = await placeBedHold(encounter.id, bedId, 10)
      setActiveHold(hold)
      setStatusMessage(
        `Temporary hold placed on bed ${hold.bed_code}. Confirm before the timer expires to assign.`,
      )
      setNowMs(Date.now())
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to place temporary bed hold.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirm = async () => {
    if (!activeHold) return
    setBusy(true)
    setError(null)
    try {
      const confirmed = await confirmBedHold(activeHold.id)
      setActiveHold(null)
      setStatusMessage(
        `Confirmed! Bed ${confirmed.bed_code} is now Occupied and assigned to ${encounter.encounter_code}.`,
      )
      await runCheck(encounter.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to confirm bed assignment.')
      setActiveHold(null)
      onChanged()
    } finally {
      setBusy(false)
    }
  }

  const handleReleaseHold = async () => {
    if (!activeHold) return
    setBusy(true)
    setError(null)
    try {
      await releaseBed(activeHold.bed_id)
      setActiveHold(null)
      setStatusMessage('Temporary hold released. Bed is available again.')
      await runCheck(encounter.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to release hold.')
    } finally {
      setBusy(false)
    }
  }

  const handleMarkNoBed = async () => {
    setBusy(true)
    setError(null)
    try {
      const res = await markBedNotRequired(encounter.id)
      setDecision(res)
      setActiveHold(null)
      setStatusMessage(res.message)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to update bed requirement.')
    } finally {
      setBusy(false)
    }
  }

  const handleReleaseAssignedBed = async () => {
    const bedId = decision?.assigned_bed?.id ?? encounter.assigned_bed_id
    if (!bedId) return
    setBusy(true)
    setError(null)
    try {
      await releaseBed(bedId)
      setStatusMessage('Assigned bed released and returned to Available.')
      await runCheck(encounter.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to release assigned bed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      className="detail-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="bed-modal-title"
      onClick={onClose}
    >
      <div className="detail-modal bed-modal" onClick={(e) => e.stopPropagation()}>
        <header className="detail-modal-header">
          <div>
            <span className="search-type-badge search-type-badge--encounter">
              Bed Allocation
            </span>
            <h2 id="bed-modal-title" className="detail-modal-title">
              {encounter.patient_name}
            </h2>
            <p className="detail-modal-code">
              {encounter.encounter_code} &middot; {encounter.patient_code} &middot;{' '}
              {encounter.department}
            </p>
          </div>
          <button
            type="button"
            className="detail-modal-close"
            onClick={onClose}
            aria-label="Close bed allocation dialog"
          >
            <CloseIcon size={18} />
          </button>
        </header>

        <div className="detail-modal-body">
          {error ? (
            <AlertBanner variant="error" title="Allocation error" message={error} />
          ) : null}

          {statusMessage ? (
            <AlertBanner
              variant={
                decision?.assigned_bed
                  ? 'notice'
                  : activeHold
                    ? 'warning'
                    : decision && decision.available_beds.length === 0
                      ? 'warning'
                      : 'notice'
              }
              title="Bed Status"
              message={statusMessage}
            />
          ) : null}

          {busy && !decision && !activeHold ? (
            <p className="queue-empty">Checking available beds&hellip;</p>
          ) : null}

          {activeHold ? (
            <div className="bed-hold-card">
              <div className="bed-hold-card-top">
                <div>
                  <p className="bed-hold-label">Temporary Hold Active</p>
                  <p className="bed-hold-code">{activeHold.bed_code}</p>
                </div>
                <span className="bed-hold-timer">
                  Expires in {formatRemaining(activeHold.expires_at, nowMs)}
                </span>
              </div>

              <div className="bed-hold-actions">
                <button
                  type="button"
                  className="btn-primary bed-action-btn"
                  disabled={busy}
                  onClick={() => void handleConfirm()}
                >
                  Confirm Bed Assignment
                </button>
                <button
                  type="button"
                  className="queue-refresh-btn"
                  disabled={busy}
                  onClick={() => void handleReleaseHold()}
                >
                  Release Hold
                </button>
              </div>
            </div>
          ) : decision?.assigned_bed ? (
            <div className="bed-hold-card bed-hold-card--assigned">
              <div>
                <p className="bed-hold-label">Assigned &amp; Occupied</p>
                <p className="bed-hold-code">
                  {decision.assigned_bed.bed_code} ({decision.assigned_bed.bed_type})
                </p>
              </div>
              <button
                type="button"
                className="queue-refresh-btn"
                disabled={busy}
                onClick={() => void handleReleaseAssignedBed()}
              >
                Release Bed
              </button>
            </div>
          ) : decision ? (
            decision.available_beds.length > 0 ? (
              <div className="bed-option-list">
                {decision.available_beds.map((bed) => (
                  <div key={bed.id} className="bed-option-row">
                    <div>
                      <p className="bed-option-code">{bed.bed_code}</p>
                      <p className="bed-option-meta">
                        {bed.bed_type} &middot; {bed.department}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn-primary bed-option-btn"
                      disabled={busy}
                      onClick={() => void handleHoldBed(bed.id)}
                    >
                      Hold Bed
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="bed-empty-state">
                <p>
                  No compatible beds are currently available in{' '}
                  <strong>{encounter.department}</strong>. The patient remains in
                  the Patient Queue with status <strong>Awaiting Bed</strong>.
                </p>
                <div className="bed-hold-actions">
                  <button
                    type="button"
                    className="btn-primary bed-action-btn"
                    disabled={busy}
                    onClick={() => void runCheck(encounter.id)}
                  >
                    Retry Availability Check
                  </button>
                  <button
                    type="button"
                    className="queue-refresh-btn"
                    disabled={busy}
                    onClick={() => void handleMarkNoBed()}
                  >
                    Continue Without Bed
                  </button>
                </div>
              </div>
            )
          ) : null}
        </div>

        <footer className="detail-modal-footer">
          {!decision?.assigned_bed && !activeHold ? (
            <button
              type="button"
              className="queue-refresh-btn"
              disabled={busy}
              onClick={() => void runCheck(encounter.id)}
            >
              Refresh Availability
            </button>
          ) : null}
          <button type="button" className="queue-refresh-btn" onClick={onClose}>
            Close
          </button>
        </footer>
      </div>
    </div>
  )
}
