import { useEffect, useState } from 'react'
import { BriefcaseBusiness, Plus, Mail, Copy, Power } from 'lucide-react'
import api from '@/lib/api'
import type { HRContact, RecruiterAccount } from '@/types'
import { cn, timeAgo } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'

const input = 'w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500'

function err(e: unknown, fallback: string) {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : fallback
}

/**
 * The company's own logins. A recruiter sees this company's drives at this
 * college and every student eligible for them, and can shortlist - nothing
 * else. Switching one off ends their session at once.
 */
export default function RecruitersPanel({ companyId, contacts }: { companyId: number; contacts: HRContact[] }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [rows, setRows] = useState<RecruiterAccount[]>([])
  const [canManage, setCanManage] = useState(false)
  const [inviting, setInviting] = useState(false)

  const load = () => api.get('/recruiters', { params: { company_id: companyId } })
    .then((r) => { setRows(r.data.recruiters); setCanManage(r.data.can_manage) })
    .catch(() => {})
  useEffect(() => { load() }, [companyId]) // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = async (r: RecruiterAccount) => {
    if (r.is_active && !(await confirm({
      title: `Switch off ${r.name}'s access?`,
      message: 'They are signed out immediately and can no longer see students or shortlist. Their past shortlists stay on the drives.',
      confirmLabel: 'Switch off', tone: 'warning',
    }))) return
    try {
      await api.put(`/recruiters/${r.id}`, { is_active: !r.is_active })
      load()
    } catch (e) {
      toast.error(err(e, 'Could not update.'))
    }
  }
  const resend = async (r: RecruiterAccount) => {
    try {
      const { data } = await api.post(`/recruiters/${r.id}/invite`)
      await navigator.clipboard?.writeText(data.url).catch(() => {})
      toast.success(data.email_status === 'sent' ? `Invite emailed to ${data.email}` : 'New invite link copied: send it to them yourself')
    } catch (e) {
      toast.error(err(e, 'Could not resend.'))
    }
  }

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <h3 className="font-semibold text-gray-800 flex items-center gap-2"><BriefcaseBusiness className="w-4 h-4 text-primary-600" />Recruiter access</h3>
          <p className="text-xs text-gray-500">Logins for this company's recruiters: they see eligible students for this company's open drives and can shortlist them.</p>
        </div>
        {canManage && (
          <button onClick={() => setInviting(true)} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium shrink-0">
            <Plus className="w-4 h-4" />Invite recruiter
          </button>
        )}
      </div>
      {rows.length === 0 ? (
        <p className="text-sm text-gray-400">No recruiter logins yet.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {rows.map((r) => (
            <li key={r.id} className="py-2.5 flex flex-wrap items-center gap-3">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900">
                  {r.name}{r.designation && <span className="text-gray-500 font-normal"> · {r.designation}</span>}
                </p>
                <p className="text-xs text-gray-500">
                  {r.email} · {r.invite_pending ? 'invite not accepted yet' : r.last_seen_at ? `last active ${timeAgo(r.last_seen_at)}` : 'not signed in yet'}
                </p>
              </div>
              <span className={cn('px-2 py-0.5 rounded-full text-[11px] font-medium', r.is_active ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500')}>
                {r.is_active ? 'Active' : 'Switched off'}
              </span>
              {canManage && (
                <div className="flex gap-1.5">
                  {r.is_active && r.invite_pending && (
                    <button onClick={() => resend(r)} className="flex items-center gap-1 px-2.5 py-1 rounded-lg border border-gray-200 hover:bg-gray-50 text-xs text-gray-700"><Mail className="w-3.5 h-3.5" />Resend</button>
                  )}
                  <button onClick={() => toggle(r)} className="flex items-center gap-1 px-2.5 py-1 rounded-lg border border-gray-200 hover:bg-gray-50 text-xs text-gray-700">
                    <Power className="w-3.5 h-3.5" />{r.is_active ? 'Switch off' : 'Reactivate'}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {inviting && <InviteModal companyId={companyId} contacts={contacts} onClose={() => setInviting(false)} onDone={load} />}
    </div>
  )
}

function InviteModal({ companyId, contacts, onClose, onDone }: { companyId: number; contacts: HRContact[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const withEmail = contacts.filter((c) => c.email)
  const [contactId, setContactId] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [designation, setDesignation] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [invite, setInvite] = useState<{ url: string; email: string; email_status: string } | null>(null)

  const pick = (id: string) => {
    setContactId(id)
    const c = withEmail.find((x) => String(x.id) === id)
    if (c) {
      setName(c.name)
      setEmail(c.email || '')
      setDesignation(c.designation || '')
    }
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (name.trim().length < 2 || !email.includes('@')) { setError('Name and work email are required.'); return }
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiters', {
        company_id: companyId, full_name: name, email, designation: designation || null,
        hr_contact_id: contactId ? Number(contactId) : null,
      })
      setInvite(data.invite)
      onDone()
    } catch (e) {
      setError(err(e, 'Could not invite this recruiter.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={!invite && !!(name || email)} panelClassName="w-full max-w-md">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>{invite ? 'Recruiter invited' : 'Invite a recruiter'}</ModalTitle>
        <ModalClose />
      </div>
      {invite ? (
        <div className="p-6 space-y-4">
          <p className="text-sm text-gray-700">
            {invite.email_status === 'sent' ? `We emailed a setup link to ${invite.email}.` : `Email isn't set up, so send this link to ${invite.email} yourself.`}
          </p>
          <div className="flex gap-2">
            <input readOnly value={invite.url} className={cn(input, 'bg-gray-50')} onFocus={(e) => e.currentTarget.select()} />
            <button onClick={() => { navigator.clipboard?.writeText(invite.url); toast.success('Link copied') }}
              className="px-3 rounded-lg bg-primary-600 hover:bg-primary-700 text-white" aria-label="Copy link"><Copy className="w-4 h-4" /></button>
          </div>
          <div className="flex justify-end"><button onClick={onClose} className="px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">Done</button></div>
        </div>
      ) : (
        <form onSubmit={submit} className="p-6 space-y-3">
          {withEmail.length > 0 && (
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">From an HR contact</span>
              <select value={contactId} onChange={(e) => pick(e.target.value)} className={input}>
                <option value="">Someone else</option>
                {withEmail.map((c) => <option key={c.id} value={c.id}>{c.name}{c.designation ? ` · ${c.designation}` : ''}</option>)}
              </select></label>
          )}
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Full name *</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} className={input} /></label>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Work email *</span>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={input} /></label>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Designation</span>
            <input value={designation} onChange={(e) => setDesignation(e.target.value)} maxLength={120} className={input} /></label>
          <p className="text-xs text-gray-400">
            They will see eligible students' name, branch, batch, CGPA, backlogs, skills, projects, training and resume for this
            company's open drives, and can shortlist them. Never phone numbers, emails or roll numbers.
          </p>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-2">
            <ModalCancelButton />
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-60">{busy ? 'Inviting...' : 'Send invite'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}
