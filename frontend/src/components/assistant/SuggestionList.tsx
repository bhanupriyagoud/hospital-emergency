import type { AssistantSuggestion } from '../../types/assistant.ts'

interface SuggestionListProps {
  suggestions: readonly AssistantSuggestion[]
  disabled?: boolean
  onSelect: (suggestion: AssistantSuggestion) => void
  compact?: boolean
}

export function SuggestionList({
  suggestions,
  disabled = false,
  onSelect,
  compact = false,
}: SuggestionListProps) {
  if (suggestions.length === 0) return null

  return (
    <div
      className={`assistant-suggestions${compact ? ' assistant-suggestions--compact' : ''}`}
      aria-label="Suggested questions"
    >
      {suggestions.map((suggestion) => (
        <button
          key={suggestion.id}
          type="button"
          className={`assistant-suggestion-card${suggestion.action_type === 'navigate' ? ' assistant-suggestion-card--nav' : ''}`}
          disabled={disabled}
          onClick={() => onSelect(suggestion)}
        >
          {suggestion.label}
        </button>
      ))}
    </div>
  )
}
