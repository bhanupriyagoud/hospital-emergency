import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ActivityIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  BedIcon,
  HeartPulseIcon,
  LayersIcon,
  StethoscopeIcon,
} from '../Icons.tsx'

interface GalleryItem {
  id: string
  name: string
  description: string
  image: string
  Icon: typeof ActivityIcon
}

const FALLBACK_IMAGE = '/images/equipment/cardiac-monitor.jpg'

const GALLERY_ITEMS: readonly GalleryItem[] = [
  {
    id: 'ventilator',
    name: 'Ventilator',
    description: 'Supports mechanical breathing and controlled oxygen delivery in critical care.',
    image: '/images/equipment/ventilator.jpg',
    Icon: ActivityIcon,
  },
  {
    id: 'patient-monitor',
    name: 'Patient Monitor',
    description: 'Tracks live ECG, SpO2, heart rate, blood pressure, and respiratory waveforms.',
    image: '/images/equipment/cardiac-monitor.jpg',
    Icon: HeartPulseIcon,
  },
  {
    id: 'defibrillator',
    name: 'Defibrillator',
    description: 'Delivers controlled electric shocks during cardiac resuscitation emergencies.',
    image: '/images/equipment/defibrillator.jpg',
    Icon: HeartPulseIcon,
  },
  {
    id: 'ecg-machine',
    name: 'ECG Machine',
    description: 'Records 12-lead electrocardiograms to evaluate rhythm and acute cardiac events.',
    image: '/images/equipment/ecg-machine.jpg',
    Icon: ActivityIcon,
  },
  {
    id: 'infusion-pump',
    name: 'Infusion Pump',
    description: 'Delivers programmable intravenous fluids and critical medications accurately.',
    image: '/images/equipment/infusion-pump.jpg',
    Icon: LayersIcon,
  },
  {
    id: 'syringe-pump',
    name: 'Syringe Pump',
    description: 'Administers precise micro-doses of continuous IV therapy in ICU and trauma care.',
    image: '/images/equipment/syringe-pump.jpg',
    Icon: StethoscopeIcon,
  },
  {
    id: 'oxygen-cylinder',
    name: 'Oxygen Cylinder',
    description: 'Provides portable supplemental oxygen for triage, bays, and patient transport.',
    image: '/images/equipment/oxygen-cylinder.jpg',
    Icon: ActivityIcon,
  },
  {
    id: 'suction-machine',
    name: 'Suction Machine',
    description: 'Rapidly clears airway secretions during intubation, trauma, and resuscitation.',
    image: '/images/equipment/suction-machine.jpg',
    Icon: StethoscopeIcon,
  },
  {
    id: 'portable-ultrasound',
    name: 'Portable Ultrasound',
    description: 'Enables rapid bedside imaging inside emergency triage and intensive care units.',
    image: '/images/equipment/portable-ultrasound.jpg',
    Icon: StethoscopeIcon,
  },
  {
    id: 'xray-machine',
    name: 'X-Ray Machine',
    description: 'Supports mobile diagnostic radiography without moving unstable patients.',
    image: '/images/equipment/xray-machine.jpg',
    Icon: LayersIcon,
  },
  {
    id: 'hospital-bed',
    name: 'Hospital Bed',
    description: 'Adjustable electric patient bed designed for comfort, monitoring, and safety.',
    image: '/images/equipment/hospital-bed.jpg',
    Icon: BedIcon,
  },
  {
    id: 'wheelchair',
    name: 'Wheelchair',
    description: 'Assists mobility-limited patients moving safely between intake and wards.',
    image: '/images/equipment/wheelchair.jpg',
    Icon: LayersIcon,
  },
  {
    id: 'stretcher',
    name: 'Stretcher',
    description: 'Hydraulic transport gurney for rapid movement and stabilization of patients.',
    image: '/images/equipment/patient-stretcher.jpg',
    Icon: BedIcon,
  },
  {
    id: 'nebulizer',
    name: 'Nebulizer',
    description: 'Delivers inhaled respiratory medication mist for acute airway relief.',
    image: '/images/equipment/nebulizer.jpg',
    Icon: ActivityIcon,
  },
  {
    id: 'pulse-oximeter',
    name: 'Pulse Oximeter',
    description: 'Measures blood oxygen saturation (SpO2) and pulse rate non-invasively.',
    image: '/images/equipment/pulse-oximeter.jpg',
    Icon: HeartPulseIcon,
  },
]

const CARD_STEP_PX = 276 // 256px card + 20px gap

interface GalleryCardProps {
  item: GalleryItem
  onSelect: (item: GalleryItem) => void
}

function GalleryCard({ item, onSelect }: GalleryCardProps) {
  const [failed, setFailed] = useState(false)
  const { Icon } = item
  return (
    <article
      className="eq-gallery-card eq-gallery-card--interactive"
      role="button"
      tabIndex={0}
      aria-label={`Check live availability for ${item.name}`}
      onClick={() => onSelect(item)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onSelect(item)
        }
      }}
    >
      <div className="eq-gallery-img-wrap">
        <img
          src={failed ? FALLBACK_IMAGE : item.image}
          alt={item.name}
          className="eq-gallery-img"
          loading="eager"
          draggable={false}
          onError={() => {
            if (!failed) setFailed(true)
          }}
        />
      </div>
      <div className="eq-gallery-body">
        <div className="eq-gallery-title-row">
          <span className="eq-gallery-icon" aria-hidden="true">
            <Icon size={15} />
          </span>
          <h3 className="eq-gallery-title">{item.name}</h3>
        </div>
        <p className="eq-gallery-desc">{item.description}</p>
        <span className="eq-gallery-cta">Check Availability &rarr;</span>
      </div>
    </article>
  )
}

interface HospitalEquipmentGalleryProps {
  onSelectEquipment?: (categoryName: string, imageUrl: string) => void
}

export function HospitalEquipmentGallery({
  onSelectEquipment,
}: HospitalEquipmentGalleryProps) {
  const trackRef = useRef<HTMLDivElement | null>(null)
  const offsetRef = useRef(0)
  const pausedRef = useRef(false)
  const touchStartXRef = useRef<number | null>(null)
  const touchStartOffsetRef = useRef(0)
  const manualBoostRef = useRef(0)
  const [isPaused, setIsPaused] = useState(false)
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined'
      ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
      : false,
  )

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  const applyTransform = useCallback(() => {
    const el = trackRef.current
    if (!el) return
    const loopWidth = el.scrollWidth / 2
    if (loopWidth <= 0) return
    let next = offsetRef.current % loopWidth
    if (next > 0) next -= loopWidth
    offsetRef.current = next
    el.style.transform = `translate3d(${next}px, 0, 0)`
  }, [])

  useEffect(() => {
    if (reducedMotion) return
    let rafId = 0
    let lastTime = performance.now()
    const SPEED_PX_PER_SEC = 42

    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastTime) / 1000)
      lastTime = now

      if (Math.abs(manualBoostRef.current) > 0.5) {
        const step = manualBoostRef.current * Math.min(1, dt * 10)
        offsetRef.current += step
        manualBoostRef.current -= step
        applyTransform()
      } else if (!pausedRef.current) {
        offsetRef.current -= SPEED_PX_PER_SEC * dt
        applyTransform()
      }

      rafId = window.requestAnimationFrame(tick)
    }

    rafId = window.requestAnimationFrame(tick)
    return () => window.cancelAnimationFrame(rafId)
  }, [applyTransform, reducedMotion])

  const nudge = (direction: 'left' | 'right') => {
    const delta = direction === 'right' ? -CARD_STEP_PX : CARD_STEP_PX
    if (reducedMotion) {
      const scroller = trackRef.current?.parentElement
      if (scroller) scroller.scrollBy({ left: -delta, behavior: 'smooth' })
      return
    }
    manualBoostRef.current += delta
  }

  const handleMouseEnter = () => {
    pausedRef.current = true
    setIsPaused(true)
  }

  const handleMouseLeave = () => {
    pausedRef.current = false
    setIsPaused(false)
  }

  const handleTouchStart = (e: React.TouchEvent<HTMLDivElement>) => {
    if (reducedMotion) return
    pausedRef.current = true
    touchStartXRef.current = e.touches[0].clientX
    touchStartOffsetRef.current = offsetRef.current
  }

  const handleTouchMove = (e: React.TouchEvent<HTMLDivElement>) => {
    if (reducedMotion || touchStartXRef.current === null) return
    const dx = e.touches[0].clientX - touchStartXRef.current
    offsetRef.current = touchStartOffsetRef.current + dx
    applyTransform()
  }

  const handleTouchEnd = () => {
    touchStartXRef.current = null
    pausedRef.current = false
  }

  return (
    <section
      className="dash-panel eq-gallery-section"
      aria-labelledby="eq-gallery-heading"
    >
      <header className="dash-panel-header eq-gallery-header">
        <div>
          <h2 id="eq-gallery-heading" className="dash-panel-title">
            Hospital Equipment Gallery
          </h2>
          <p className="dash-panel-sub">
            Explore essential medical equipment used in emergency and hospital care.
          </p>
        </div>

        <div className="eq-gallery-controls" aria-label="Gallery navigation">
          <button
            type="button"
            className="eq-gallery-arrow"
            aria-label="Scroll equipment gallery left"
            onClick={() => nudge('left')}
          >
            <ArrowLeftIcon size={16} />
          </button>
          <button
            type="button"
            className="eq-gallery-arrow"
            aria-label="Scroll equipment gallery right"
            onClick={() => nudge('right')}
          >
            <ArrowRightIcon size={16} />
          </button>
        </div>
      </header>

      <div
        className={`eq-gallery-viewport${isPaused ? ' is-paused' : ''}${reducedMotion ? ' is-reduced' : ''}`}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        onFocus={handleMouseEnter}
        onBlur={handleMouseLeave}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchEnd}
      >
        <div ref={trackRef} className="eq-gallery-track">
          <div className="eq-gallery-group">
            {GALLERY_ITEMS.map((item) => (
              <GalleryCard
                key={`a-${item.id}`}
                item={item}
                onSelect={(it) => onSelectEquipment?.(it.name, it.image)}
              />
            ))}
          </div>
          {!reducedMotion ? (
            <div className="eq-gallery-group" aria-hidden="true">
              {GALLERY_ITEMS.map((item) => (
                <GalleryCard
                  key={`b-${item.id}`}
                  item={item}
                  onSelect={(it) => onSelectEquipment?.(it.name, it.image)}
                />
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  )
}
