import { useState } from 'react'
import api from '@/lib/api'
import { ContactBlock, LegalPage, OPERATOR } from './legal'

type Status = { kind: 'idle' | 'sending' | 'sent' | 'error'; message?: string }

// `contact-field` / `contact-label` carry the dark repaint for the signed-out
// presentation; see the .legal-body.on-dark rules in index.css.
const field =
  'contact-field w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 focus:outline-none focus:ring-2 focus:ring-primary-500'
const label = 'contact-label mb-1 block text-sm font-medium text-gray-700'

export default function Contact() {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [message, setMessage] = useState('')
  // Honeypot: a human never sees this, so anything in it means a bot.
  const [website, setWebsite] = useState('')
  const [status, setStatus] = useState<Status>({ kind: 'idle' })

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim() || !email.trim() || !message.trim()) {
      setStatus({ kind: 'error', message: 'Please fill in your name, email and message.' })
      return
    }
    setStatus({ kind: 'sending' })
    try {
      const { data } = await api.post('/contact', { name, email, phone, message, website })
      if (data?.ok) {
        setStatus({ kind: 'sent' })
        setName(''); setEmail(''); setPhone(''); setMessage('')
      } else {
        setStatus({ kind: 'error', message: data?.error ?? 'Your message could not be sent.' })
      }
    } catch {
      setStatus({
        kind: 'error',
        message: `Your message could not be sent. Please email ${OPERATOR.email} directly.`,
      })
    }
  }

  return (
    <LegalPage title="Contact Us" effective={false}>
      <p>
        We&rsquo;d be glad to help with any question about MyJobCoach — whether you are a student,
        a college or an employer. Send us a message and we&rsquo;ll reply by email as soon as we
        can.
      </p>

      {status.kind === 'sent' ? (
        <div
          role="status"
          className="contact-done mt-8 rounded-xl border border-green-200 bg-green-50 p-5 text-sm text-green-800"
        >
          <p className="font-semibold">Thanks — your message is on its way.</p>
          <p className="mt-1">
            We&rsquo;ll reply to the email address you gave us. If it is urgent, write to{' '}
            <a href={`mailto:${OPERATOR.email}`}>{OPERATOR.email}</a>.
          </p>
          <button
            type="button"
            onClick={() => setStatus({ kind: 'idle' })}
            className="mt-3 text-sm font-medium text-primary-700 hover:underline"
          >
            Send another message
          </button>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="mt-8 space-y-4">
          <label className="block">
            <span className={label}>
              Name <span aria-hidden="true" className="text-red-500">*</span>
            </span>
            <input
              type="text" autoComplete="name" maxLength={120} value={name}
              onChange={(e) => setName(e.target.value)} className={field} required
            />
          </label>
          <label className="block">
            <span className={label}>
              Email <span aria-hidden="true" className="text-red-500">*</span>
            </span>
            <input
              type="email" autoComplete="email" maxLength={200} value={email}
              onChange={(e) => setEmail(e.target.value)} className={field} required
            />
          </label>
          <label className="block">
            <span className={label}>Phone number</span>
            <input
              type="tel" autoComplete="tel" maxLength={30} value={phone}
              onChange={(e) => setPhone(e.target.value)} className={field}
            />
          </label>
          <label className="block">
            <span className={label}>
              Message <span aria-hidden="true" className="text-red-500">*</span>
            </span>
            <textarea
              rows={6} maxLength={5000} value={message}
              onChange={(e) => setMessage(e.target.value)} className={field} required
            />
          </label>

          {/* Honeypot, hidden from people and from screen readers. */}
          <div aria-hidden="true" className="hidden">
            <label htmlFor="website">Leave this field empty</label>
            <input
              id="website" name="website" type="text" tabIndex={-1} autoComplete="off"
              value={website} onChange={(e) => setWebsite(e.target.value)}
            />
          </div>

          {status.kind === 'error' && (
            <div role="alert" className="contact-error rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {status.message}
            </div>
          )}

          <button
            type="submit"
            disabled={status.kind === 'sending'}
            className="contact-submit rounded-lg bg-primary-600 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-700 disabled:opacity-60"
          >
            {status.kind === 'sending' ? 'Sending…' : 'Submit'}
          </button>
        </form>
      )}

      <ContactBlock />
    </LegalPage>
  )
}
