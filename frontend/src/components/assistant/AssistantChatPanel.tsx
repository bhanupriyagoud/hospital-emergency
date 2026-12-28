import { useEffect, useRef } from 'react'
import { CloseIcon } from '../Icons.tsx'
import type {
  AssistantStatusResponse,
  AssistantSuggestion,
  ChatMessageItem,
} from '../../types/assistant.ts'
import { AssistantMessage } from './AssistantMessage.tsx'
import { ChatInput } from './ChatInput.tsx'
import { DoctorAvatar } from './DoctorAvatar.tsx'
import { SuggestionList } from './SuggestionList.tsx'

interface AssistantChatPanelProps {
  messages: readonly ChatMessageItem[]
  suggestions: readonly AssistantSuggestion[]
  status: AssistantStatusResponse | null
  sending: boolean
  onSend: (message: string) => void
  onSelectSuggestion: (suggestion: AssistantSuggestion) => void
  onClear: () => void
  onMinimize: () => void
  onClose: () => void
}

export function AssistantChatPanel({
  messages,
  suggestions,
  status,
  sending,
  onSend,
  onSelectSuggestion,
  onClear,
  onMinimize,
  onClose,
}: AssistantChatPanelProps) {
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const modeBadge =
    status?.mode === 'llm'
      ? `AI · ${status.model ?? 'Assistant'}`
      : status?.mode === 'disabled'
        ? 'Offline'
        : 'Hospital Assistant'

  return (
    <section
      className="assistant-panel"
      role="dialog"
      aria-label="MedCoord Doctor Assistant"
    >
      <header className="assistant-header">
        <div className="assistant-header-id">
          <DoctorAvatar size="md" showStatusDot />
          <div className="assistant-header-copy">
            <h2 className="assistant-title">MedCoord Doctor Assistant</h2>
            <p className="assistant-status-row">
              <span className="assistant-online-dot" aria-hidden="true" />
              <span>Online</span>
              <span className="assistant-mode-pill">{modeBadge}</span>
            </p>
          </div>
        </div>

        <div className="assistant-header-actions">
          <button
            type="button"
            className="assistant-ctrl-btn"
            onClick={onClear}
            title="Clear conversation"
            aria-label="Clear conversation"
          >
            Clear
          </button>
          <button
            type="button"
            className="assistant-ctrl-btn assistant-ctrl-btn--icon"
            onClick={onMinimize}
            title="Minimize assistant"
            aria-label="Minimize assistant"
          >
            &minus;
          </button>
          <button
            type="button"
            className="assistant-ctrl-btn assistant-ctrl-btn--icon"
            onClick={onClose}
            title="Close assistant"
            aria-label="Close assistant"
          >
            <CloseIcon size={15} />
          </button>
        </div>
      </header>

      <div className="assistant-body">
        {messages.map((msg) => (
          <AssistantMessage
            key={msg.id}
            message={msg}
            onRetry={sending ? undefined : onSend}
          />
        ))}

        {sending ? (
          <div className="assistant-msg assistant-msg--bot" aria-live="polite">
            <DoctorAvatar size="sm" className="assistant-msg-avatar" />
            <div className="assistant-bubble assistant-bubble--bot assistant-typing">
              <span />
              <span />
              <span />
            </div>
          </div>
        ) : null}

        {suggestions.length > 0 && !sending ? (
          <div className="assistant-suggest-wrap">
            <p className="assistant-suggest-label">Suggested for this page</p>
            <SuggestionList
              suggestions={suggestions}
              disabled={sending}
              onSelect={onSelectSuggestion}
              compact={messages.length > 1}
            />
          </div>
        ) : null}

        <div ref={endRef} />
      </div>

      <footer className="assistant-footer">
        <ChatInput disabled={sending} onSend={onSend} />
        <p className="assistant-disclaimer">
          Operations support only &mdash; does not diagnose or replace clinical
          judgment. Enter to send &middot; Shift+Enter for new line.
        </p>
      </footer>
    </section>
  )
}
