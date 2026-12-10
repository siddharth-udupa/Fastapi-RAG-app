import type { SourceChunk } from '../types.ts'

interface SourcesProps {
  sources: SourceChunk[]
  usedContext?: boolean
}

export default function Sources({ sources, usedContext }: SourcesProps) {
  if (!usedContext || sources.length === 0) {
    return (
      <div className="mt-3 text-xs text-gray-500">
        No matching document context was found for this answer.
      </div>
    )
  }

  return (
    <div className="mt-3 flex flex-col gap-1.5">
      <div className="mt-1 text-xs font-semibold uppercase tracking-[0.06em] text-gray-500">
        Sources ({sources.length})
      </div>

      {sources.map((source) => {
        const location = ['page', 'slide', 'sheet']
          .map((key) => source.metadata?.[key])
          .find((value) => value !== undefined)

        return (
          <details
            key={source.chunk_id}
            className="overflow-hidden rounded-lg border border-gray-200 bg-gray-50"
          >
            <summary className="flex min-w-0 cursor-pointer items-center gap-2 px-2.5 py-2 text-xs text-gray-700">
              <span className="min-w-0 [overflow-wrap:anywhere]">
                {source.filename} &middot; chunk {source.chunk_index}
                {location !== undefined && <> &middot; {location}</>}
              </span>
              <span className="ml-auto whitespace-nowrap text-gray-500">
                {Math.round(source.similarity * 100)}% semantic match
              </span>
            </summary>
            <pre className="max-h-[220px] overflow-auto whitespace-pre-wrap border-t border-gray-200 bg-white p-2.5 text-[0.76rem] text-gray-700 [overflow-wrap:anywhere]">
              {source.content}
            </pre>
          </details>
        )
      })}
    </div>
  )
}
