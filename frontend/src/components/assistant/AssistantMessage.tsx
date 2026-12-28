import type { ReactNode } from 'react'
import { FlaskDemoIcon, ShieldCheckIcon } from '../Icons.tsx'
import type { ChatMessageItem } from '../../types/assistant.ts'
import { DoctorAvatar } from './DoctorAvatar.tsx'

interface AssistantMessageProps {
  message: ChatMessageItem
  onRetry?: (prompt: string) => void
}

function renderInlineFormatting(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={index} className="assistant-inline-code">
          {part.slice(1, -1)}
        </code>
      )
    }
    return <span key={index}>{part}</span>
  })
}

function renderStructuredText(content: string): ReactNode {
  const blocks = content.split(/\n\n+/)
  return blocks.map((block, bIdx) => {
    const lines = block.split('\n')
    const isList = lines.every((line) => /^\s*([-*]|\d+\.)\s+/.test(line))
    if (isList) {
      return (
        <ul key={bIdx} className="assistant-msg-list">
          {lines.map((line, lIdx) => (
            <li key={lIdx}>
              {renderInlineFormatting(line.replace(/^\s*([-*]|\d+\.)\s+/, ''))}
            </li>
          ))}
        </ul>
      )
    }
    return (
      <p key={bIdx} className="assistant-msg-para">
        {lines.map((line, lIdx) => (
          <span key={lIdx}>
            {lIdx > 0 ? <br /> : null}
            {renderInlineFormatting(line.replace(/^\s*[-*]\s+/, '• '))}
          </span>
        ))}
      </p>
    )
  })
}

function formatTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export function AssistantMessage({ message, onRetry }: AssistantMessageProps) {
  const isUser = message.role === 'user'

  if (isUser) {
    return (
      <div className="assistant-msg assistant-msg--user">
        <div className="assistant-bubble assistant-bubble--user">
          <p className="assistant-msg-para">{message.content}</p>
          <span className="assistant-msg-time">
            {formatTime(message.createdAt)}
          </span>
        </div>
      </div>
    )
  }

  const res = message.response

  return (
    <div className="assistant-msg assistant-msg--bot">
      <DoctorAvatar size="sm" className="assistant-msg-avatar" />
      <div
        className={`assistant-bubble assistant-bubble--bot${message.error ? ' assistant-bubble--error' : ''}`}
      >
        {res && res.metrics.length > 0 ? (
          <div className="assistant-chip-row">
            {res.metrics.map((chip) => (
              <span
                key={chip.label}
                className={`assistant-chip assistant-chip--${chip.tone}`}
              >
                <span className="assistant-chip-label">{chip.label}:</span>{' '}
                <strong>{chip.value}</strong>
              </span>
            ))}
          </div>
        ) : null}

        <div className="assistant-msg-body">
          {renderStructuredText(message.error ?? message.content)}
        </div>

        {res?.fallback_notice ? (
          <div className="assistant-fallback-note">
            <FlaskDemoIcon size={12} />
            <span>{res.fallback_notice}</span>
          </div>
        ) : null}

        {res?.medical_safety_note ? (
          <div className="assistant-safety-note">
            <ShieldCheckIcon size={12} />
            <span>{res.medical_safety_note}</span>
          </div>
        ) : null}

        {message.error && message.retryPrompt && onRetry ? (
          <button
            type="button"
            className="assistant-retry-btn"
            onClick={() => onRetry(message.retryPrompt!)}
          >
            Retry
          </button>
        ) : null}

        {res ? (
          <footer className="assistant-msg-meta">
            <span className="assistant-source-tag">
              {res.source === 'Live PostgreSQL data' ? 'Live Hospital Data' : res.source}
            </span>
            <span>&middot;</span>
            <span>{res.mode === 'llm' ? `AI (${res.model ?? 'Assistant'})` : 'Operations Assistant'}</span>
            <span>&middot;</span>
            <span>{formatTime(res.retrieved_at)}</span>
          </footer>
        ) : (
          <span className="assistant-msg-time">
            {formatTime(message.createdAt)}
          </span>
        )}
      </div>
    </div>
  )
}
