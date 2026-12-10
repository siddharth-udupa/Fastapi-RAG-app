import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'

import type { MetadataFilters } from '../types.ts'

interface ComposerProps {
  busy: boolean
  onAsk: (question: string, metadataFilters: MetadataFilters) => void
}

const FILTER_INPUT = 'min-w-0 rounded-md border border-gray-200 bg-white px-2 py-1.5 text-sm'

export default function Composer({ busy, onAsk }: ComposerProps) {
  const [question, setQuestion] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Grow the textarea with its content, up to the same 160px cap as before.
  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`
  }, [question])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = question.trim()
    if (!trimmed || busy) return

    const fields = new FormData(event.currentTarget)
    onAsk(trimmed, {
      source: String(fields.get('source') || '') || undefined,
      file_type: String(fields.get('file_type') || '').trim().toLowerCase() || undefined,
      page: Number(fields.get('page')) || undefined,
      slide: Number(fields.get('slide')) || undefined,
      sheet: String(fields.get('sheet') || '') || undefined,
    })
    setQuestion('')
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <div className="shrink-0 px-3 pb-[calc(12px+env(safe-area-inset-bottom))] pt-2 md:px-7 md:pb-5 md:pt-3">
      <form className="mx-auto max-w-[820px]" onSubmit={handleSubmit}>
        <details className="mb-2 text-xs text-gray-600">
          <summary className="w-fit cursor-pointer px-1 py-1">Filter sources</summary>
          <div className="grid grid-cols-2 gap-2 rounded-lg border border-gray-200 bg-gray-50 p-2 sm:grid-cols-5">
            <label className="grid min-w-0 gap-1">
              Filename
              <input name="source" placeholder="notes.pdf" className={FILTER_INPUT} />
            </label>
            <label className="grid min-w-0 gap-1">
              File type
              <input name="file_type" placeholder="pdf" className={FILTER_INPUT} />
            </label>
            <label className="grid min-w-0 gap-1">
              Page
              <input name="page" type="number" min={1} step={1} className={FILTER_INPUT} />
            </label>
            <label className="grid min-w-0 gap-1">
              Slide
              <input name="slide" type="number" min={1} step={1} className={FILTER_INPUT} />
            </label>
            <label className="grid min-w-0 gap-1">
              Sheet
              <input name="sheet" className={FILTER_INPUT} />
            </label>
          </div>
        </details>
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

        <div className="hidden px-1 pt-2 text-xs text-gray-500 md:block">
          Enter to send &middot; Shift+Enter for a new line
        </div>
      </form>
    </div>
  )
}
