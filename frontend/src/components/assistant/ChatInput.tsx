import { useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { ArrowRightIcon } from '../Icons.tsx'

interface ChatInputProps {
  disabled?: boolean
  onSend: (message: string) => void
}

export function ChatInput({ disabled = false, onSend }: ChatInputProps) {
  const [value, setValue] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const submitMessage = () => {
    const trimmed = value.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setValue('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    submitMessage()
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submitMessage()
    }
  }

  return (
    <form className="assistant-input-bar" onSubmit={handleSubmit}>
      <textarea
        ref={textareaRef}
        rows={1}
        className="assistant-textarea"
        placeholder="Ask about waiting cases, beds, patients..."
        aria-label="Message MedCoord Doctor Assistant"
        value={value}
        disabled={disabled}
        maxLength={800}
        onKeyDown={handleKeyDown}
        onChange={(event) => {
          setValue(event.target.value)
          const el = event.target
          el.style.height = 'auto'
          el.style.height = `${Math.min(el.scrollHeight, 110)}px`
        }}
      />
      <button
        type="submit"
        className="assistant-send-btn"
        disabled={disabled || !value.trim()}
        aria-label="Send message"
      >
        <ArrowRightIcon size={18} />
      </button>
    </form>
  )
}
