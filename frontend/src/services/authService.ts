import { apiRequest } from './api.ts'
import type {
  AuthSessionResponse,
  LoginPayload,
  RegisterPayload,
  UserPublic,
} from '../types/api.ts'

export function loginRequest(
  payload: LoginPayload,
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>('/auth/login', {
    method: 'POST',
    body: payload,
    skipUnauthorizedRedirect: true,
  })
}

export function registerRequest(
  payload: RegisterPayload,
): Promise<UserPublic> {
  return apiRequest<UserPublic>('/auth/register', {
    method: 'POST',
    body: payload,
    skipUnauthorizedRedirect: true,
  })
}

export function fetchCurrentSession(
  signal?: AbortSignal,
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>('/auth/me', {
    method: 'GET',
    signal,
    skipUnauthorizedRedirect: true,
  })
}

export function logoutRequest(): Promise<void> {
  return apiRequest<void>('/auth/logout', {
    method: 'POST',
    skipUnauthorizedRedirect: true,
  })
}

export function updateOwnProfile(payload: {
  full_name?: string
  department?: string
  shift_details?: string
}): Promise<UserPublic> {
  return apiRequest<UserPublic>('/auth/me', {
    method: 'PATCH',
    body: payload,
  })
}

export function changePasswordRequest(payload: {
  current_password: string
  new_password: string
}): Promise<UserPublic> {
  return apiRequest<UserPublic>('/auth/change-password', {
    method: 'POST',
    body: payload,
  })
}
