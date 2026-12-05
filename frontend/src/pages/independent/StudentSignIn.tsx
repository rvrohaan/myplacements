import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import api from '@/lib/api'
import { apiError } from '@/pages/portal/coach-ui'
import AuthCard, { fieldClass, submitClass } from './AuthCard'
import TermsNotice from '@/components/TermsNotice'
import { selfServePortal } from './portal'

/** Email sign-in for the self-serve portals: students with no college, and
 *  employers’ HR. */
export default function StudentSignIn() {
  const portal = selfServePortal()
  const navigate = useNavigate()
  const login = useAuthStore((s) => s.login)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [unconfirmed, setUnconfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [resent, setResent] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim() || !password) { setError('Enter your email and password.'); return }
    setBusy(true)
    setError('')
    setUnconfirmed(false)
    try {
      const user = await login(email.trim(), password)
      navigate(user.must_reset_password ? '/reset-password' : portal.home, { replace: true })
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response?.status
      if (status === 403) {
        setUnconfirmed(true)
        setError(apiError(err, 'Confirm your email first.'))
      } else {
        // Vague on purpose: naming the wrong half would say which emails exist.
        setError('That email and password don’t match. Check them and try again.')
      }
    } finally {
      setBusy(false)
    }
  }

  const resend = async () => {
    await api.post(`/auth/${portal.kind}/resend`, { email: email.trim() }).catch(() => {})
    setResent(true)
  }

  return (
    <AuthCard title="Welcome back" subtitle={portal.signInSubtitle}>
      <form onSubmit={submit} noValidate className="space-y-4">
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Email</span>
          <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={fieldClass} />
        </label>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Password</span>
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={fieldClass} />
        </label>
        {error && (
          <div role="alert" className="px-3 py-2 bg-red-500/10 border border-red-400/30 rounded-lg text-red-200 text-sm">
            {error}
            {unconfirmed && (
              resent
                ? <p className="mt-1 text-xs text-gray-300">Sent again — check your inbox and spam folder.</p>
                : <button type="button" onClick={resend} className="block mt-1 text-xs font-medium text-sky-300 hover:underline">Send the link again</button>
            )}
          </div>
        )}
        <button type="submit" disabled={busy} className={submitClass}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <TermsNotice className="pt-1" />
      </form>
      <div className="mt-5 flex justify-between text-sm">
        <Link to="/forgot-password" className="text-sky-400 hover:underline">Forgot password?</Link>
        <Link to="/signup" className="text-sky-400 hover:underline font-medium">Create an account</Link>
      </div>
      <p className="mt-6 text-xs text-gray-400">{portal.elsewhere}</p>
    </AuthCard>
  )
}
