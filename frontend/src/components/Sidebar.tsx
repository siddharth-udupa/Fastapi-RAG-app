import type { ApiRequest } from '../api.ts'
import UploadPanel from './UploadPanel.tsx'

export default function Sidebar({ request }: { request: ApiRequest }) {
  return (
    <aside className="flex max-h-[42dvh] flex-col gap-2 overflow-y-auto border-b border-gray-200 bg-white px-4 py-3 md:max-h-none md:gap-3.5 md:border-b-0 md:border-r md:px-5 md:py-6">
      <div className="flex items-center gap-2.5 text-[1.05rem] font-bold">
        <span className="grid h-[34px] w-[34px] place-items-center rounded-[10px] bg-blue-600 text-sm text-white">
          R
        </span>
        RAG Chat
      </div>

      <p className="hidden text-sm text-gray-500 md:block">
        Upload documents, then ask questions about them.
      </p>

      <UploadPanel request={request} />
    </aside>
  )
}
