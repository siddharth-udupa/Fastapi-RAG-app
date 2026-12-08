import type { QueryResponse, SourceChunk, UploadResponse, UserProfile } from './types.ts'

// All backend routes live under /api/v1 (see app/api/router.py).
// Override the base URL at build time with VITE_API_BASE_URL if the frontend
// is hosted on a different origin than the API.
const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

async function readError(response: Response, fallback: string): Promise<string> {
  const data: { detail?: unknown } | null = await response.json().catch(() => null)
  const detail = data?.detail
  if (detail === 'LOGIN_BAD_CREDENTIALS') return 'The email or password is incorrect.'
  if (detail === 'REGISTER_USER_ALREADY_EXISTS') return 'An account already exists for this email.'
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'reason' in detail && typeof detail.reason === 'string') {
    return detail.reason
  }
  return `${fallback} (${response.status})`
}

export type ApiRequest = (path: string, options?: RequestInit) => Promise<Response>

export const sessionRequest: ApiRequest = (path, options) => {
  const headers = new Headers(options?.headers)
  headers.set('X-RAG-Session', '1')
  return fetch(`${API_BASE}${path}`, { ...options, headers, credentials: 'include' })
}

export async function registerAccount(email: string, password: string): Promise<void> {
  const response = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!response.ok) throw new Error(await readError(response, 'Registration failed'))
}

export async function getSessionUser(signal?: AbortSignal): Promise<UserProfile | null> {
  const response = await sessionRequest('/auth/session/me', { signal, cache: 'no-store' })
  if (response.status === 401) return null
  if (!response.ok) throw new Error(await readError(response, 'Could not check your session'))
  return response.json()
}

export async function signIn(email: string, password: string): Promise<UserProfile> {
  const response = await sessionRequest('/auth/session/login', {
    method: 'POST',
    body: new URLSearchParams({ username: email, password }),
  })
  if (!response.ok) throw new Error(await readError(response, 'Sign-in failed'))

  const user = await getSessionUser()
  if (!user) {
    throw new Error('Could not start a session. Allow cookies and use HTTPS or localhost.')
  }
  return user
}

export async function signOut(): Promise<void> {
  const response = await sessionRequest('/auth/session/logout', { method: 'POST' })
  if (!response.ok && response.status !== 401) {
    throw new Error(await readError(response, 'Sign-out failed'))
  }
}

export async function uploadDocument(request: ApiRequest, file: File): Promise<UploadResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await request('/documents/upload', {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    throw new Error(await readError(response, 'Upload failed'))
  }

  return response.json()
}

export async function askQuestion(request: ApiRequest, question: string): Promise<QueryResponse> {
  const response = await request('/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })

  if (!response.ok) {
    throw new Error(await readError(response, 'Request failed'))
  }

  return response.json()
}

interface SourcesEvent {
  name: 'sources'
  data: {
    sources: SourceChunk[]
    used_context: boolean
  }
}

interface TokenEvent {
  name: 'token'
  data: {
    text: string
  }
}

interface DoneEvent {
  name: 'done'
  data: {
    model: string
  }
}

interface ErrorEvent {
  name: 'error'
  data: {
    message?: string
  }
}

type StreamEvent = SourcesEvent | TokenEvent | DoneEvent | ErrorEvent

/**
 * Read the SSE stream from POST /query/stream and yield one parsed event at a
 * time. Chunks can split events, so incomplete text stays in the buffer until
 * a blank line marks the end of an event.
 */
export async function* streamQuestion(
  request: ApiRequest,
  question: string,
  { onOpen }: { onOpen?: () => void } = {},
): AsyncGenerator<StreamEvent, void, unknown> {
  const response = await request('/query/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })

  if (!response.ok) {
    throw new Error(await readError(response, 'Request failed'))
  }

  if (!response.body) {
    throw new Error('Streaming is not supported by this browser.')
  }

  onOpen?.()

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let streamError: string | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    buffer = buffer.replace(/\r\n/g, '\n')

    let boundary
    while ((boundary = buffer.indexOf('\n\n')) !== -1) {
      const rawEvent = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      const event = parseEvent(rawEvent)

      if (event.name === 'error') {
        streamError = event.data.message || 'The language model request failed.'
        continue
      }

      yield event
    }
  }

  if (streamError) {
    throw new Error(streamError)
  }
}

function parseEvent(rawEvent: string): StreamEvent {
  let name = 'message'
  const dataLines: string[] = []

  for (const line of rawEvent.split('\n')) {
    if (line.startsWith('event:')) {
      name = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice('data:'.length).trim())
    }
  }

  const data = dataLines.length ? JSON.parse(dataLines.join('\n')) : {}
  return { name, data } as StreamEvent
}
