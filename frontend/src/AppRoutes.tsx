import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router'

import App from './App.tsx'
import { getSessionUser, sessionRequest, signOut, type ApiRequest } from './api.ts'
import AuthPage from './pages/AuthPage.tsx'
import type { UserProfile } from './types.ts'

type Session =
  | { status: 'checking' }
  | { status: 'anonymous'; notice?: string }
  | { status: 'signed-in'; user: UserProfile }
  | { status: 'unavailable' }

export default function AppRoutes() {
  const [session, setSession] = useState<Session>({ status: 'checking' })

  useEffect(() => {
    const controller = new AbortController()
    getSessionUser(controller.signal).then(
      (user) => {
        if (controller.signal.aborted) return
        setSession(user ? { status: 'signed-in', user } : { status: 'anonymous' })
      },
      () => {
        if (!controller.signal.aborted) setSession({ status: 'unavailable' })
      },
    )
    return () => controller.abort()
  }, [])

  if (session.status === 'checking') {
    return <main role="status" className="grid min-h-dvh place-items-center text-sm">Checking session…</main>
  }

  if (session.status === 'unavailable') {
    return (
      <main className="grid min-h-dvh place-items-center px-4 text-center text-sm">
        <div>
          <p role="alert">Could not connect to the server to check your session.</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-3 font-semibold text-blue-700 underline"
          >
            Retry
          </button>
        </div>
      </main>
    )
  }

  const request: ApiRequest = async (path, options) => {
    const response = await sessionRequest(path, options)
    if (response.status === 401) {
      setSession((current) =>
        current === session
          ? { status: 'anonymous', notice: 'Your session has ended. Sign in again.' }
          : current,
      )
    }
    return response
  }

  async function handleSignOut() {
    await signOut()
    setSession((current) => current === session ? { status: 'anonymous' } : current)
  }

  return (
    <Routes>
      <Route
        path="/"
        element={session.status === 'signed-in'
          ? <App email={session.user.email} request={request} onSignOut={handleSignOut} />
          : <Navigate to="/auth" replace />}
      />
      <Route
        path="/auth"
        element={session.status === 'signed-in'
          ? <Navigate to="/" replace />
          : <AuthPage notice={session.notice} onSignIn={(user) => setSession({ status: 'signed-in', user })} />}
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
