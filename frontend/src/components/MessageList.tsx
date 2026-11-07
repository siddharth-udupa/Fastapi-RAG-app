import { useEffect, useRef } from 'react'

import type { ChatMessage } from '../types.ts'
import Message from './Message.tsx'

interface MessageListProps {
  messages: ChatMessage[]
}

export default function MessageList({ messages }: MessageListProps) {
  const listRef = useRef<HTMLDivElement>(null)

  // Follow the conversation as tokens arrive.
  useEffect(() => {
    const list = listRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [messages])

  return (
    <div
      ref={listRef}
      className="flex min-h-0 flex-1 flex-col gap-[18px] overflow-y-auto overscroll-contain scroll-smooth px-3.5 pb-2 pt-[18px] md:px-7 md:pb-3 md:pt-7"
    >
      {messages.map((message) => (
        <Message key={message.id} message={message} />
      ))}
    </div>
  )
}
