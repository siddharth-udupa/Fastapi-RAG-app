import { useState } from 'react'

import { askQuestion, streamQuestion, type ApiRequest } from './api.ts'
import ChatHeader from './components/ChatHeader.tsx'
import Composer from './components/Composer.tsx'
import MessageList from './components/MessageList.tsx'
import Sidebar from './components/Sidebar.tsx'
import type { ChatMessage } from './types.ts'

const GREETING: ChatMessage = {
  id: 'greeting',
  role: 'assistant',
  content: 'Hi! Upload a document on the left, then ask me anything about it.',
}

// crypto.randomUUID() only exists in secure contexts, so a plain counter keeps
// message IDs working when the app is served over plain HTTP on a LAN.
let nextMessageId = 0

function createMessageId(): string {
  nextMessageId += 1
  return `message-${nextMessageId}`
}

interface AppProps {
  email: string
  request: ApiRequest
  onSignOut: () => Promise<void>
}

export default function App({ email, request, onSignOut }: AppProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING])
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [stream, setStream] = useState(true)

  function patchMessage(id: string, patch: Partial<ChatMessage>) {
    setMessages((current) =>
      current.map((message) => (message.id === id ? { ...message, ...patch } : message)),
    )
  }

  function appendToken(id: string, text: string) {
    setMessages((current) =>
      current.map((message) => {
        if (message.id !== id) return message
        return {
          ...message,
          content: (message.thinking ? '' : message.content) + text,
          thinking: false,
        }
      }),
    )
  }

  async function handleAsk(question: string) {
    if (!question || busy) return

    setBusy(true)
    setStatus('Retrieving documents...')

    const replyId = createMessageId()
    setMessages((current) => [
      ...current,
      { id: createMessageId(), role: 'user', content: question },
      { id: replyId, role: 'assistant', content: 'Thinking...', thinking: true, sources: null },
    ])

    try {
      if (stream) {
        for await (const event of streamQuestion(request, question, {
          onOpen: () => setStatus('Generating answer...'),
        })) {
          if (event.name === 'sources') {
            patchMessage(replyId, {
              sources: event.data.sources,
              usedContext: event.data.used_context,
            })
          } else if (event.name === 'token') {
            appendToken(replyId, event.data.text)
          }
        }
      } else {
        const data = await askQuestion(request, question)
        patchMessage(replyId, {
          content: data.answer,
          thinking: false,
          sources: data.sources,
          usedContext: data.used_context,
        })
      }
    } catch (error) {
      patchMessage(replyId, {
        content: error instanceof Error ? error.message : 'The request failed.',
        thinking: false,
        error: true,
      })
    } finally {
      setBusy(false)
      setStatus('')
    }
  }

  return (
    <div className="grid h-dvh grid-cols-1 grid-rows-[auto_minmax(0,1fr)] overflow-hidden md:grid-cols-[300px_minmax(0,1fr)] md:grid-rows-1">
      <Sidebar request={request} />

      <main className="flex min-h-0 min-w-0 flex-col overflow-hidden">
        <ChatHeader status={status} email={email} onSignOut={onSignOut} />
        <MessageList messages={messages} />
        <Composer
          busy={busy}
          stream={stream}
          onStreamChange={setStream}
          onAsk={handleAsk}
        />
      </main>
    </div>
  )
}
