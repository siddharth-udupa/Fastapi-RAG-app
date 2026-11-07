import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'

interface ComposerProps {
  busy: boolean
  stream: boolean
  onStreamChange: (value: boolean) => void
  onAsk: (question: string) => void
}

export default function Composer({ busy, stream, onStreamChange, onAsk }: ComposerProps) {
  const [question, setQuestion] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Grow the textarea with its content, up to the same 160px cap as before.
  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`
  }, [question])

  function submit() {
    const trimmed = question.trim()
    if (!trimmed || busy) return
    onAsk(trimmed)
    setQuestion('')
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    submit()
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="shrink-0 px-3 pb-[calc(12px+env(safe-area-inset-bottom))] pt-2 md:px-7 md:pb-5 md:pt-3">
      <form className="mx-auto max-w-[820px]" onSubmit={handleSubmit}>
        <div className="flex items-end gap-2.5 rounded-[14px] border border-gray-200 bg-white py-2 pl-3.5 pr-2 shadow-[0_2px_10px_rgba(0,0,0,0.04)] transition focus-within:border-blue-600 focus-within:ring-[3px] focus-within:ring-blue-600/10 max-[420px]:py-1.5 max-[420px]:pl-3 max-[420px]:pr-1.5">
          <textarea
            ref={textareaRef}
            rows={1}
            maxLength={2000}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question about your documents..."
            aria-label="Your question"
            className="max-h-[160px] flex-1 resize-none border-0 bg-transparent py-2 text-base leading-normal text-inherit outline-none placeholder:text-gray-400"
          />
          <button
            type="submit"
            aria-label="Send"
            disabled={busy || !question.trim()}
            className="h-10 w-10 shrink-0 rounded-[10px] bg-blue-600 text-lg text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 max-[420px]:h-[38px] max-[420px]:w-[38px]"
          >
            &#8593;
          </button>
        </div>

        <div className="flex items-center justify-end gap-3 px-1 pt-2 text-xs text-gray-500 md:justify-between">
          <span className="hidden md:inline">
            Enter to send &middot; Shift+Enter for a new line
          </span>
          <label className="flex cursor-pointer items-center gap-1.5">
            <input
              type="checkbox"
              checked={stream}
              onChange={(event) => onStreamChange(event.target.checked)}
              className="accent-blue-600"
            />
            Stream response
          </label>
        </div>
      </form>
    </div>
  )
}
