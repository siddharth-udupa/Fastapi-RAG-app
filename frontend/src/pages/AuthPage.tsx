import { useState, type FormEvent } from 'react'

import { registerAccount, signIn } from '../api.ts'
import type { UserProfile } from '../types.ts'

const fieldClass =
  'mt-1.5 w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-200'

interface AuthPageProps {
  onSignIn: (user: UserProfile) => void
  notice?: string
}

export default function AuthPage({ onSignIn, notice }: AuthPageProps) {
  const [registering, setRegistering] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [accountCreated, setAccountCreated] = useState(false)

  const title = registering ? 'Create an account' : 'Sign in'

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return

    const fields = new FormData(event.currentTarget)
    const email = String(fields.get('email')).trim()
    const password = String(fields.get('password'))
    setBusy(true)
    setError('')

    try {
      if (registering) {
        await registerAccount(email, password)
        setAccountCreated(true)
        setRegistering(false)
      }
      onSignIn(await signIn(email, password))
    } catch (error) {
      setError(error instanceof Error ? error.message : 'The request failed. Try again.')
    } finally {
      setBusy(false)
    }
  }

  function toggleMode() {
    setRegistering((current) => !current)
    setError('')
    setAccountCreated(false)
  }

  return (
    <main className="grid min-h-dvh place-items-center px-4 py-8">
      <section
        aria-labelledby="auth-title"
        className="w-full max-w-sm rounded-2xl border border-gray-200 bg-white p-6 shadow-sm sm:p-8"
      >
        <div className="mb-6 flex items-center gap-2.5 text-sm font-semibold">
          <span aria-hidden="true" className="grid size-8 place-items-center rounded-lg bg-blue-600 text-white">
            R
          </span>
          RAG Chat
        </div>

        <h1 id="auth-title" className="text-2xl font-bold tracking-tight">{title}</h1>

        {(accountCreated || notice) && (
          <p role="status" className="mt-3 text-sm text-gray-600">
            {accountCreated ? 'Account created. Sign in to continue.' : notice}
          </p>
        )}

        <form onSubmit={handleSubmit} aria-busy={busy} className="mt-5 space-y-4">
          <div>
            <label htmlFor="email" className="text-sm font-medium">Email</label>
            <input id="email" name="email" type="email" autoComplete="username" required className={fieldClass} />
          </div>
          <div>
            <label htmlFor="password" className="text-sm font-medium">Password</label>
            <input
              key={String(registering)}
              id="password"
              name="password"
              type="password"
              autoComplete={registering ? 'new-password' : 'current-password'}
              minLength={registering ? 12 : undefined}
              maxLength={registering ? 128 : undefined}
              aria-describedby={registering ? 'password-help' : undefined}
              required
              className={fieldClass}
            />
            {registering && (
              <p id="password-help" className="mt-1.5 text-xs text-gray-600">Use 12 to 128 characters.</p>
            )}
          </div>

          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}

          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {busy ? 'Please wait…' : title}
          </button>
        </form>

        <p className="mt-5 text-sm text-gray-600">
          {registering ? 'Already have an account?' : 'New to RAG Chat?'}{' '}
          <button
            type="button"
            onClick={toggleMode}
            disabled={busy}
            className="font-semibold text-blue-700 underline-offset-4 hover:underline disabled:opacity-60"
          >
            {registering ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </section>
    </main>
  )
}
