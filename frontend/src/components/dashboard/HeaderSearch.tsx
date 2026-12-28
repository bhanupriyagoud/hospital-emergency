import { useEffect, useRef, useState } from 'react'
import { CloseIcon, SearchIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import { searchRecords } from '../../services/patientService.ts'
import type { SearchResultItem } from '../../types/api.ts'

interface HeaderSearchProps {
  query: string
  onQueryChange: (value: string) => void
  onSelectResult: (item: SearchResultItem) => void
}

const DEBOUNCE_MS = 280

export function HeaderSearch({
  query,
  onQueryChange,
  onSelectResult,
}: HeaderSearchProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [results, setResults] = useState<SearchResultItem[]>([])
  const [searchedQuery, setSearchedQuery] = useState('')

  const trimmed = query.trim()

  useEffect(() => {
    if (!trimmed) {
      return
    }

    const controller = new AbortController()
    const timerId = window.setTimeout(() => {
      setLoading(true)
      setError(null)
      searchRecords(trimmed, controller.signal)
        .then((response) => {
          setResults(response.results)
          setSearchedQuery(response.query)
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === 'AbortError') return
          if (err instanceof ApiError && err.status === 401) return
          setResults([])
          setSearchedQuery(trimmed)
          setError(
            err instanceof ApiError
              ? err.message
              : 'Search request failed. Please try again.',
          )
        })
        .finally(() => {
          if (!controller.signal.aborted) {
            setLoading(false)
          }
        })
    }, DEBOUNCE_MS)

    return () => {
      window.clearTimeout(timerId)
      controller.abort()
    }
  }, [trimmed])

  useEffect(() => {
    const handlePointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  const handleClear = () => {
    onQueryChange('')
    setResults([])
    setError(null)
    setLoading(false)
    setSearchedQuery('')
    setOpen(false)
    inputRef.current?.focus()
  }

  const showDropdown = open && trimmed.length > 0
  const isDebouncing = trimmed.length > 0 && trimmed !== searchedQuery && !error

  return (
    <div className="dash-search-container" ref={containerRef}>
      <div className="dash-search-box">
        <SearchIcon size={16} className="dash-search-icon" />
        <input
          ref={inputRef}
          type="text"
          role="combobox"
          aria-label="Search patients, encounters, case IDs, or zones"
          aria-expanded={showDropdown}
          aria-controls="header-search-dropdown"
          aria-autocomplete="list"
          className={`dash-search-input${query ? ' dash-search-input--has-clear' : ''}`}
          placeholder="Search patient, ID, case, or zone..."
          value={query}
          onFocus={() => {
            if (trimmed) setOpen(true)
          }}
          onChange={(event) => {
            const next = event.target.value
            onQueryChange(next)
            setOpen(next.trim().length > 0)
            if (!next.trim()) {
              setResults([])
              setError(null)
              setLoading(false)
              setSearchedQuery('')
            }
          }}
        />
        {query ? (
          <button
            type="button"
            className="dash-search-clear"
            onClick={handleClear}
            aria-label="Clear search"
          >
            <CloseIcon size={14} />
          </button>
        ) : null}
      </div>

      {showDropdown ? (
        <div
          id="header-search-dropdown"
          className="search-dropdown"
          role="listbox"
          aria-label="Search results"
        >
          {loading || isDebouncing ? (
            <div className="search-dropdown-state">
              Searching hospital records&hellip;
            </div>
          ) : error ? (
            <div className="search-dropdown-state search-dropdown-state--error">
              {error}
            </div>
          ) : results.length === 0 ? (
            <div className="search-dropdown-state">
              No matching records found for &ldquo;{trimmed}&rdquo;.
            </div>
          ) : (
            <ul className="search-result-list">
              {results.map((item) => (
                <li key={`${item.type}-${item.id}`} role="option" aria-selected={false}>
                  <button
                    type="button"
                    className="search-result-item"
                    onClick={() => {
                      setOpen(false)
                      onSelectResult(item)
                    }}
                  >
                    <div className="search-result-top">
                      <span className={`search-type-badge search-type-badge--${item.type}`}>
                        {item.type}
                      </span>
                      <span className="search-result-code">{item.primary_code}</span>
                      {item.secondary_code ? (
                        <span className="search-result-secondary">
                          {item.secondary_code}
                        </span>
                      ) : null}
                      {item.priority ? (
                        <span
                          className={`queue-priority queue-priority--${item.priority} search-result-priority`}
                        >
                          {item.priority}
                        </span>
                      ) : null}
                    </div>

                    <p className="search-result-title">{item.title}</p>

                    <p className="search-result-meta">
                      <span>{item.department_or_zone}</span>
                      {item.status ? <span>&middot; {item.status}</span> : null}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  )
}
