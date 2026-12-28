export type PageContext =
  | 'dashboard'
  | 'emergency_intake'
  | 'patient_queue'
  | 'bed_management'
  | 'equipment_management'
  | 'staff_management'
  | 'patient_transfers'
  | 'audit_history'
  | 'settings'

export interface AssistantSuggestion {
  id: string
  label: string
  prompt: string
  action_type: 'ask' | 'navigate'
  target_route: string | null
}

export interface AssistantMetricChip {
  label: string
  value: string
  tone: 'teal' | 'blue' | 'amber' | 'red' | 'navy'
}

export interface AssistantVerifiedRecord {
  type?: string
  code?: string
  patient_code?: string
  name?: string
  department?: string
  priority?: string | null
  status?: string | null
  wait_minutes?: number
  timestamp?: string
}

export interface AssistantResponse {
  answer: string
  mode: 'llm' | 'fallback' | 'disabled'
  provider: string
  model: string | null
  source: 'Live PostgreSQL data' | 'Operational guidance' | 'Safety policy'
  retrieved_at: string
  tools_used: string[]
  metrics: AssistantMetricChip[]
  verified_records: AssistantVerifiedRecord[]
  suggestions: AssistantSuggestion[]
  fallback_notice: string | null
  medical_safety_note: string | null
}

export interface AssistantStatusResponse {
  enabled: boolean
  mode: 'llm' | 'fallback' | 'disabled'
  provider: string
  model: string | null
}

export interface AssistantHistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant'
  content: string
  createdAt: string
  response?: AssistantResponse
  error?: string
  retryPrompt?: string
}
