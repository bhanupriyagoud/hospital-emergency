import { useCallback, useEffect, useState } from 'react'
import { ROUTES, useRouter } from '../../router/router.ts'
import type { AppRoute } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  fetchAssistantStatus,
  fetchAssistantSuggestions,
  sendAssistantMessage,
} from '../../services/assistantService.ts'
import type {
  AssistantHistoryMessage,
  AssistantStatusResponse,
  AssistantSuggestion,
  ChatMessageItem,
  PageContext,
} from '../../types/assistant.ts'
import { AssistantChatPanel } from './AssistantChatPanel.tsx'
import { DoctorAvatar } from './DoctorAvatar.tsx'
import '../../styles/assistant.css'

const ROUTE_TO_CONTEXT: Partial<Record<AppRoute, PageContext>> = {
  [ROUTES.dashboard]: 'dashboard',
  [ROUTES.emergencyIntake]: 'emergency_intake',
  [ROUTES.patientQueue]: 'patient_queue',
  [ROUTES.bedManagement]: 'bed_management',
  [ROUTES.equipmentManagement]: 'equipment_management',
  [ROUTES.staffManagement]: 'staff_management',
  [ROUTES.patientTransfers]: 'patient_transfers',
  [ROUTES.auditHistory]: 'audit_history',
  [ROUTES.settings]: 'settings',
}

function createWelcomeMessage(): ChatMessageItem {
  return {
    id: 'welcome-msg',
    role: 'assistant',
    content:
      'Hello! I’m your **MedCoord Doctor Assistant**. I can check live hospital counts (waiting cases, beds, equipment, staff, transfers), look up patients by ID or name, and explain operational workflows. How can I help?',
    createdAt: new Date().toISOString(),
  }
}

export function FloatingAssistant() {
  const { pathname, navigate } = useRouter()
  const pageContext: PageContext =
    ROUTE_TO_CONTEXT[pathname as AppRoute] ?? 'dashboard'

  const [isOpen, setIsOpen] = useState(false)
  const [sending, setSending] = useState(false)
  const [status, setStatus] = useState<AssistantStatusResponse | null>(null)
  const [suggestions, setSuggestions] = useState<AssistantSuggestion[]>([])
  const [messages, setMessages] = useState<ChatMessageItem[]>(() => [
    createWelcomeMessage(),
  ])

  useEffect(() => {
    const controller = new AbortController()
    fetchAssistantStatus(controller.signal)
      .then(setStatus)
      .catch(() => {
        // Leave status null silently if unreachable until user opens chat.
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!isOpen) return
    const controller = new AbortController()
    fetchAssistantSuggestions(pageContext, controller.signal)
      .then(setSuggestions)
      .catch(() => {
        setSuggestions([])
      })
    return () => controller.abort()
  }, [isOpen, pageContext])

  const handleSend = useCallback(
    async (rawPrompt: string) => {
      const prompt = rawPrompt.trim()
      if (!prompt || sending) return

      const userMsg: ChatMessageItem = {
        id: `u-${Date.now()}`,
        role: 'user',
        content: prompt,
        createdAt: new Date().toISOString(),
      }

      const history: AssistantHistoryMessage[] = messages
        .filter((m) => m.id !== 'welcome-msg' && !m.error)
        .slice(-8)
        .map((m) => ({ role: m.role, content: m.content }))

      setMessages((prev) => [...prev, userMsg])
      setSending(true)

      try {
        const res = await sendAssistantMessage({
          message: prompt,
          pageContext,
          history,
        })
        setSuggestions(res.suggestions)
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: 'assistant',
            content: res.answer,
            createdAt: res.retrieved_at,
            response: res,
          },
        ])
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return
        const message =
          err instanceof ApiError
            ? err.message
            : 'Unable to reach the assistant right now. Please try again.'
        setMessages((prev) => [
          ...prev,
          {
            id: `e-${Date.now()}`,
            role: 'assistant',
            content: '',
            createdAt: new Date().toISOString(),
            error: message,
            retryPrompt: prompt,
          },
        ])
      } finally {
        setSending(false)
      }
    },
    [messages, pageContext, sending],
  )

  const handleSelectSuggestion = useCallback(
    (suggestion: AssistantSuggestion) => {
      if (suggestion.action_type === 'navigate' && suggestion.target_route) {
        navigate(suggestion.target_route as AppRoute)
        return
      }
      void handleSend(suggestion.prompt)
    },
    [handleSend, navigate],
  )

  const handleClear = useCallback(() => {
    setMessages([createWelcomeMessage()])
  }, [])

  return (
    <div className="floating-assistant-root">
      {isOpen ? (
        <AssistantChatPanel
          messages={messages}
          suggestions={suggestions}
          status={status}
          sending={sending}
          onSend={(text) => {
            void handleSend(text)
          }}
          onSelectSuggestion={handleSelectSuggestion}
          onClear={handleClear}
          onMinimize={() => setIsOpen(false)}
          onClose={() => setIsOpen(false)}
        />
      ) : null}

      <button
        type="button"
        className={`assistant-launcher${isOpen ? ' assistant-launcher--open' : ''}`}
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-label={
          isOpen
            ? 'Minimize MedCoord Doctor Assistant'
            : 'Open MedCoord Doctor Assistant'
        }
        title="MedCoord Doctor Assistant — Online"
      >
        <span className="assistant-launcher-ring" aria-hidden="true" />
        <DoctorAvatar size="lg" showStatusDot animated={!isOpen} />
      </button>
    </div>
  )
}
