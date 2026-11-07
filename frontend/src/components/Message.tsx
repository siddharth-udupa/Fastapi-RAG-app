import type { ChatMessage } from '../types.ts'
import Sources from './Sources.tsx'

interface MessageProps {
  message: ChatMessage
}

export default function Message({ message }: MessageProps) {
  const isUser = message.role === 'user'
  const sources = message.sources

  return (
    <div className={`flex ${isUser ? 'justify-end' : ''}`}>
      <div
        className={`max-w-[92%] rounded-2xl px-4 py-3 shadow-sm md:max-w-[min(680px,82%)] ${
          isUser
            ? 'rounded-br-[4px] bg-blue-600 text-white'
            : 'rounded-bl-[4px] border border-gray-200 bg-white'
        }`}
      >
        <div
          className={`whitespace-pre-wrap leading-relaxed [overflow-wrap:anywhere] ${
            message.thinking ? 'text-gray-500' : ''
          } ${message.error ? 'text-red-700' : ''}`}
        >
          {message.content}
        </div>

        {Array.isArray(sources) && (
          <Sources sources={sources} usedContext={message.usedContext} />
        )}
      </div>
    </div>
  )
}
