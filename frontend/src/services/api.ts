const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

type UnauthorizedHandler = () => void
let onUnauthorizedHandler: UnauthorizedHandler | null = null

export function setUnauthorizedHandler(
  handler: UnauthorizedHandler | null,
): void {
  onUnauthorizedHandler = handler
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  skipUnauthorizedRedirect?: boolean
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const contentType = response.headers.get('content-type') ?? ''
    if (contentType.includes('application/json')) {
      const data = (await response.json()) as { detail?: unknown }
      if (typeof data.detail === 'string' && data.detail.trim()) {
        return data.detail
      }
      if (Array.isArray(data.detail) && data.detail.length > 0) {
        const first = data.detail[0] as { msg?: string }
        if (typeof first?.msg === 'string') {
          return first.msg
        }
      }
    }
  } catch {
    // Fall back to HTTP status message below.
  }

  if (response.status >= 500) {
    return 'Hospital service is temporarily unavailable. Please try again.'
  }
  if (response.status === 403) {
    return 'Your role does not have permission to view this resource.'
  }
  if (response.status === 401) {
    return 'Your session has expired. Please sign in again.'
  }
  return `Request failed (${response.status}).`
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { body, headers, skipUnauthorizedRedirect = false, ...rest } = options
  const normalizedPath = path.startsWith('/') ? path : `/${path}`

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${normalizedPath}`, {
      ...rest,
      credentials: 'include',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error
    }
    throw new ApiError(
      0,
      'Unable to connect to the hospital server. Please try again shortly.',
    )
  }

  if (!response.ok) {
    const message = await extractErrorMessage(response)
    if (response.status === 401 && !skipUnauthorizedRedirect) {
      onUnauthorizedHandler?.()
    }
    throw new ApiError(response.status, message)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}
