import { apiRequest } from './api.ts'
import type {
  AssistantHistoryMessage,
  AssistantResponse,
  AssistantStatusResponse,
  AssistantSuggestion,
  PageContext,
} from '../types/assistant.ts'

export function fetchAssistantStatus(
  signal?: AbortSignal,
): Promise<AssistantStatusResponse> {
  return apiRequest<AssistantStatusResponse>('/assistant/status', { signal })
}

export function fetchAssistantSuggestions(
  page: PageContext,
  signal?: AbortSignal,
): Promise<AssistantSuggestion[]> {
  return apiRequest<AssistantSuggestion[]>(
    `/assistant/suggestions?page=${encodeURIComponent(page)}`,
    { signal },
  )
}

export function sendAssistantMessage(params: {
  message: string
  pageContext: PageContext
  history: AssistantHistoryMessage[]
  signal?: AbortSignal
}): Promise<AssistantResponse> {
  return apiRequest<AssistantResponse>('/assistant/chat', {
    method: 'POST',
    signal: params.signal,
    body: {
      message: params.message,
      page_context: params.pageContext,
      history: params.history.slice(-8),
    },
  })
}
