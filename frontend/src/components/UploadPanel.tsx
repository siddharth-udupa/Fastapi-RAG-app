import { useRef, useState } from 'react'
import type { ChangeEvent } from 'react'

import { uploadDocument, type ApiRequest } from '../api.ts'

type UploadResultType = 'info' | 'success' | 'error'

interface UploadResult {
  type: UploadResultType
  message: string
}

export default function UploadPanel({ request }: { request: ApiRequest }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState<UploadResult | null>(null)

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    setFile(event.target.files?.[0] ?? null)
    setResult(null)
  }

  async function handleUpload() {
    if (!file || uploading) return

    setUploading(true)
    setResult({
      type: 'info',
      message: 'Parsing and embedding... this can take a few seconds.',
    })

    try {
      const data = await uploadDocument(request, file)
      setResult({
        type: 'success',
        message: `Indexed ${data.chunks_created} chunks from ${data.filename}.`,
      })
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
    } catch (error) {
      setResult({
        type: 'error',
        message: error instanceof Error ? error.message : 'Upload failed.',
      })
    } finally {
      setUploading(false)
    }
  }

  const resultColor =
    result?.type === 'success'
      ? 'text-emerald-700'
      : result?.type === 'error'
        ? 'text-red-700'
        : 'text-gray-500'

  return (
    <section className="mt-0 flex flex-wrap items-center gap-2 md:mt-3 md:block">
      <h2 className="hidden text-xs font-semibold uppercase tracking-[0.08em] text-gray-500 md:mb-2.5 md:block">
        Documents
      </h2>

      <label
        htmlFor="fileInput"
        className="flex-1 basis-[140px] cursor-pointer rounded-[10px] border border-dashed border-slate-300 bg-gray-50 px-3 py-2 text-left text-sm text-gray-500 transition hover:border-blue-600 hover:bg-blue-50 hover:text-blue-600 focus-within:border-blue-600 focus-within:bg-blue-50 focus-within:text-blue-600 md:block md:px-3.5 md:py-[18px] md:text-center"
      >
        <strong className="inline font-semibold md:block">Choose a file</strong>{' '}
        <span className="text-xs max-[420px]:hidden">
          PDF, Word, PowerPoint, Excel, text, Markdown or HTML
        </span>
      </label>
      <input
        ref={inputRef}
        id="fileInput"
        type="file"
        accept=".pdf,.docx,.pptx,.xlsx,.txt,.md,.markdown,.csv,.tsv,.json,.yaml,.yml,.xml,.log,.html,.htm"
        className="hidden"
        onChange={handleFileChange}
      />

      <div className="min-h-0 basis-full text-xs text-gray-900 [overflow-wrap:anywhere] md:my-2 md:min-h-[1.2em] md:basis-auto">
        {file?.name ?? ''}
      </div>

      <button
        type="button"
        onClick={handleUpload}
        disabled={!file || uploading}
        className="w-auto rounded-lg bg-blue-600 px-3.5 py-2 font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300 md:w-full"
      >
        {uploading ? 'Uploading...' : 'Upload & index'}
      </button>

      <p
        className={`min-h-[1.2em] basis-full text-xs [overflow-wrap:anywhere] md:mt-2.5 ${resultColor}`}
      >
        {result?.message ?? ''}
      </p>
    </section>
  )
}
