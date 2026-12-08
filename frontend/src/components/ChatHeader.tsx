import { useState } from 'react'

interface ChatHeaderProps {
  status: string
  email: string
  onSignOut: () => Promise<void>
}

export default function ChatHeader({ status, email, onSignOut }: ChatHeaderProps) {
  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState('')

  async function handleSignOut() {
    if (signingOut) return
    setSigningOut(true)
    setError('')
    try {
      await onSignOut()
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not sign out. Try again.')
    } finally {
      setSigningOut(false)
    }
  }

  return (
    <header className="shrink-0 border-b border-gray-200 bg-white/85 px-4 py-2.5 backdrop-blur md:px-7 md:py-3.5">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-base font-bold">Chat</h1>
          <p className="hidden text-xs text-gray-500 md:block">
            Answers grounded in your uploaded documents
          </p>
        </div>
        <div className="flex min-w-0 items-center gap-2 sm:gap-3">
          <span className="truncate text-xs text-gray-600" title={email}>{email}</span>
          <button
            type="button"
            disabled={signingOut}
            onClick={handleSignOut}
            className="shrink-0 rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-medium hover:bg-gray-50 disabled:opacity-60"
          >
            {signingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </div>
      {status && <p role="status" className="mt-1 text-xs text-gray-600">{status}</p>}
      {error && <p role="alert" className="mt-1 text-right text-xs text-red-700">{error}</p>}
    </header>
  )
}
