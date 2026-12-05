import { useState } from 'react'
import { Link } from 'react-router-dom'
import { MailCheck } from 'lucide-react'
import api from '@/lib/api'
import { apiError } from '@/pages/portal/coach-ui'
import AuthCard, { fieldClass, submitClass } from '@/pages/independent/AuthCard'

/** An employer's HR signs up. The account works once the emailed link is
 *  clicked; students show only once we have approved the company. */
export default function RecruiterSignUp() {
  const [form, setForm] = useState({ full_name: '', email: '', password: '', company_name: '', job_title: '', website: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sentTo, setSentTo] = useState('')
  const set = (k: keyof typeof form, v: string) => { setForm((f) => ({ ...f, [k]: v })); setError('') }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (form.full_name.trim().length < 2) { setError('Enter your full name.'); return }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) { setError('That doesn’t look like an email address.'); return }
    if (form.password.length < 8) { setError('Use a password of at least 8 characters.'); return }
    if (form.company_name.trim().length < 2) { setError('Enter your company’s name.'); return }
    setBusy(true)
    try {
      await api.post('/auth/employer/signup', {
        full_name: form.full_name.trim(), email: form.email.trim(), password: form.password,
        company_name: form.company_name.trim(), job_title: form.job_title.trim() || null,
        website: form.website.trim() || null,
      })
      setSentTo(form.email.trim())
    } catch (err) {
      setError(apiError(err, 'Could not create your account. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  if (sentTo) {
    return (
      <AuthCard title="Check your email">
        <div className="flex items-start gap-3 bg-blue-500/10 border border-blue-300/20 rounded-lg p-4">
          <MailCheck className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-sm text-gray-200">
            We’ve sent a link to <strong>{sentTo}</strong>. Click it to confirm your email. If your company is new to
            MyJobCoach, we’ll check it and email you when you can start searching — usually within a working day.
          </p>
        </div>
        <p className="mt-5 text-sm text-gray-400">Already confirmed? <Link to="/login" className="text-sky-400 hover:underline">Sign in</Link></p>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Hire on MyJobCoach"
      subtitle="Find students and graduates by the skills they’ve shown, with what their college and training verified marked as such.">
      <form onSubmit={submit} noValidate className="space-y-3">
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Full name</span>
          <input autoComplete="name" value={form.full_name} onChange={(e) => set('full_name', e.target.value)} maxLength={120} className={fieldClass} />
        </label>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Work email</span>
          <input type="email" autoComplete="email" value={form.email} onChange={(e) => set('email', e.target.value)} className={fieldClass} placeholder="you@company.com" />
          <span className="block text-xs text-gray-400 mt-1">Colleagues with the same company email share one account.</span>
        </label>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Password</span>
          <input type="password" autoComplete="new-password" value={form.password} onChange={(e) => set('password', e.target.value)} className={fieldClass} />
          <span className="block text-xs text-gray-400 mt-1">At least 8 characters</span>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="block text-sm font-medium text-gray-200 mb-1">Company</span>
            <input autoComplete="organization" value={form.company_name} onChange={(e) => set('company_name', e.target.value)} maxLength={160} className={fieldClass} />
          </label>
          <label className="block">
            <span className="block text-sm font-medium text-gray-200 mb-1">Your role <span className="text-gray-400 font-normal">(optional)</span></span>
            <input autoComplete="organization-title" value={form.job_title} onChange={(e) => set('job_title', e.target.value)} maxLength={120} className={fieldClass} placeholder="Talent Acquisition" />
          </label>
        </div>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Company website <span className="text-gray-400 font-normal">(optional)</span></span>
          <input type="url" value={form.website} onChange={(e) => set('website', e.target.value)} maxLength={300} className={fieldClass} placeholder="https://" />
        </label>
        {error && <p role="alert" className="px-3 py-2 bg-red-500/10 border border-red-400/30 rounded-lg text-red-200 text-sm">{error}</p>}
        <button type="submit" disabled={busy} className={submitClass}>{busy ? 'Creating…' : 'Create account'}</button>
      </form>
      <p className="mt-5 text-sm text-gray-400">Already have an account? <Link to="/login" className="text-sky-400 hover:underline">Sign in</Link></p>
    </AuthCard>
  )
}
