import type { QueryResponse, SourceChunk, UploadResponse } from './types.ts'

// All backend routes live under /api/v1 (see app/api/router.py).
// Override the base URL at build time with VITE_API_BASE_URL if the frontend
// is hosted on a different origin than the API.
const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

async function readError(response: Response, fallback: string): Promise<string> {
  const data: { detail?: string } = await response.json().catch(() => ({}))
  return data.detail || `${fallback} (${response.status})`
}

export async function uploadDocument(file: File): Promise<UploadResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/documents/upload`, {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    throw new Error(await readError(response, 'Upload failed'))
  }

  return response.json()
}

export async function askQuestion(question: string): Promise<QueryResponse> {
  const response = await fetch(`${API_BASE}/query`, {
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
  question: string,
  { onOpen }: { onOpen?: () => void } = {},
): AsyncGenerator<StreamEvent, void, unknown> {
  const response = await fetch(`${API_BASE}/query/stream`, {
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
