interface ChatHeaderProps {
  status: string
}

export default function ChatHeader({ status }: ChatHeaderProps) {
  return (
    <header className="flex shrink-0 items-start justify-between gap-4 border-b border-gray-200 bg-white/85 px-4 py-2.5 backdrop-blur md:items-center md:px-7 md:py-3.5">
      <div>
        <h1 className="text-base font-bold">Chat</h1>
        <p className="hidden text-xs text-gray-500 md:block">
          Answers grounded in your uploaded documents
        </p>
      </div>
      <span
        role="status"
        className={`max-w-[55%] text-right text-xs text-gray-500 md:max-w-none md:whitespace-nowrap ${
          status ? '' : 'hidden'
        }`}
      >
        {status}
      </span>
    </header>
  )
}
