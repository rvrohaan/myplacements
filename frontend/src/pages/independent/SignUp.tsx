import { useState } from 'react'
import { Link } from 'react-router-dom'
import { MailCheck } from 'lucide-react'
import api from '@/lib/api'
import { apiError } from '@/pages/portal/coach-ui'
import AuthCard, { fieldClass, submitClass } from './AuthCard'

const THIS_YEAR = new Date().getFullYear()

/** Self-registration. The account works once the emailed link is clicked. */
export default function SignUp() {
  const [form, setForm] = useState({ full_name: '', email: '', password: '', branch: '', programme: '', graduation_year: String(THIS_YEAR + 1) })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sentTo, setSentTo] = useState('')
  const set = (k: keyof typeof form, v: string) => { setForm((f) => ({ ...f, [k]: v })); setError('') }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (form.full_name.trim().length < 2) { setError('Enter your full name.'); return }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) { setError('That doesn’t look like an email address.'); return }
    if (form.password.length < 8) { setError('Use a password of at least 8 characters.'); return }
    if (form.branch.trim().length < 2) { setError('Enter what you study, e.g. Computer Science or Commerce.'); return }
    const year = Number(form.graduation_year)
    if (!Number.isInteger(year) || year < 2000 || year > 2045) { setError('Enter the year you graduate, e.g. 2027.'); return }
    setBusy(true)
    try {
      await api.post('/auth/student/signup', {
        full_name: form.full_name.trim(), email: form.email.trim(), password: form.password,
        branch: form.branch.trim(), programme: form.programme.trim() || null, graduation_year: year,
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
            We’ve sent a link to <strong>{sentTo}</strong>. Click it to confirm your email and start using your account.
            It can take a minute — check your spam folder too.
          </p>
        </div>
        <p className="mt-5 text-sm text-gray-400">Already confirmed? <Link to="/login" className="text-sky-400 hover:underline">Sign in</Link></p>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Create your account"
      subtitle="Free forever: mock interviews, exams, a study plan, your placement passport and job openings.">
      <form onSubmit={submit} noValidate className="space-y-3">
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Full name</span>
          <input autoComplete="name" value={form.full_name} onChange={(e) => set('full_name', e.target.value)} maxLength={120} className={fieldClass} />
        </label>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Email</span>
          <input type="email" autoComplete="email" value={form.email} onChange={(e) => set('email', e.target.value)} className={fieldClass} />
        </label>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">Password</span>
          <input type="password" autoComplete="new-password" value={form.password} onChange={(e) => set('password', e.target.value)} className={fieldClass} />
          <span className="block text-xs text-gray-400 mt-1">At least 8 characters</span>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="block text-sm font-medium text-gray-200 mb-1">Degree <span className="text-gray-400 font-normal">(optional)</span></span>
            <input value={form.programme} onChange={(e) => set('programme', e.target.value)} maxLength={80} className={fieldClass} placeholder="B.Tech, MBA…" />
          </label>
          <label className="block">
            <span className="block text-sm font-medium text-gray-200 mb-1">Graduating in</span>
            <input type="number" inputMode="numeric" value={form.graduation_year} onChange={(e) => set('graduation_year', e.target.value)} className={fieldClass} />
          </label>
        </div>
        <label className="block">
          <span className="block text-sm font-medium text-gray-200 mb-1">What you study</span>
          <input value={form.branch} onChange={(e) => set('branch', e.target.value)} maxLength={80} className={fieldClass} placeholder="Computer Science, Commerce, Mechanical…" />
        </label>
        {error && <p role="alert" className="px-3 py-2 bg-red-500/10 border border-red-400/30 rounded-lg text-red-200 text-sm">{error}</p>}
        <button type="submit" disabled={busy} className={submitClass}>{busy ? 'Creating…' : 'Create account'}</button>
      </form>
      <p className="mt-5 text-sm text-gray-400">Already have an account? <Link to="/login" className="text-sky-400 hover:underline">Sign in</Link></p>
    </AuthCard>
  )
}
