import { useState } from 'react'
import { Link } from 'react-router-dom'
import api from '@/lib/api'
import AuthCard, { fieldClass, submitClass } from './AuthCard'
import { selfServePortal } from './portal'

/** Asks for a reset link. Says the same thing whatever the address, so the
 *  form cannot be used to find out who has an account. */
export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim()) return
    setBusy(true)
    await api.post(`/auth/${selfServePortal().kind}/forgot`, { email: email.trim() }).catch(() => {})
    setBusy(false)
    setSent(true)
  }

  return (
    <AuthCard title="Reset your password" subtitle={sent ? undefined : 'We’ll email you a link to choose a new one.'}>
      {sent ? (
        <p className="text-sm text-gray-200 bg-blue-500/10 border border-blue-300/20 rounded-lg p-4">
          If <strong>{email.trim()}</strong> has a confirmed account, a reset link is on its way. Check your spam folder too.
        </p>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-4">
          <label className="block">
            <span className="block text-sm font-medium text-gray-200 mb-1">Email</span>
            <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={fieldClass} />
          </label>
          <button type="submit" disabled={busy || !email.trim()} className={submitClass}>{busy ? 'Sending…' : 'Send reset link'}</button>
        </form>
      )}
      <p className="mt-5 text-sm text-gray-400"><Link to="/login" className="text-sky-400 hover:underline">Back to sign in</Link></p>
    </AuthCard>
  )
}
