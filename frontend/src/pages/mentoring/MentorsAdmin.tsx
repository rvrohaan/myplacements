import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { HandHeart, Plus, Check, X, Pause, Play, Mail, Copy, Star, MessagesSquare, UserPlus } from 'lucide-react'
import api from '@/lib/api'
import type { MentorQuestionItem, StaffMentor, User } from '@/types'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'
import { Chips, KindBadge, QuestionThread, ghostBtn, inputClass, primaryBtn } from './mentoring-ui'

interface Roster {
  mentors: StaffMentor[]
  stats: { active: number; pending: number; sessions_30d: Record<string, number>; average_rating: number | null; unanswered_questions: number }
  groups: string[]
  can_manage: boolean
}

const STATUS_STYLE: Record<StaffMentor['status'], string> = {
  pending: 'bg-amber-50 text-amber-700',
  active: 'bg-green-50 text-green-700',
  paused: 'bg-gray-100 text-gray-600',
  declined: 'bg-rose-50 text-rose-700',
}

/** The placement cell's view: who mentors, whether it is working, and the
 *  Q&A groups to keep an eye on. */
export default function MentorsAdmin() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<Roster | null>(null)
  const [error, setError] = useState('')
  const [adding, setAdding] = useState<'external' | 'faculty' | null>(null)
  const [tab, setTab] = useState<'roster' | 'questions'>('roster')
  const [isMentor, setIsMentor] = useState(false)

  const load = () => api.get<Roster>('/mentoring').then((r) => setData(r.data)).catch((e) => setError(apiError(e, 'Could not load mentors.')))
  useEffect(() => {
    load()
    api.get('/mentor/me').then(() => setIsMentor(true)).catch(() => {})
  }, [])

  const setStatus = async (m: StaffMentor, status: 'active' | 'paused' | 'declined') => {
    if (status === 'declined' && !(await confirm({ title: `Decline ${m.name}?`, message: 'They will not be listed as a mentor.', confirmLabel: 'Decline', tone: 'warning' }))) return
    try {
      await api.put(`/mentoring/${m.id}`, { status })
      load()
    } catch (err) {
      toast.error(apiError(err, 'Could not update.'))
    }
  }
  const resend = async (m: StaffMentor) => {
    try {
      const { data: inv } = await api.post(`/mentoring/${m.id}/invite`)
      await navigator.clipboard?.writeText(inv.url).catch(() => {})
      toast.success(inv.email_status === 'sent' ? `Invite emailed to ${inv.email}` : 'New invite link copied: send it to them yourself')
    } catch (err) {
      toast.error(apiError(err, 'Could not resend.'))
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!data) return <p className="text-center py-20 text-gray-400">Loading...</p>
  const s30 = data.stats.sessions_30d
  const pending = data.mentors.filter((m) => m.status === 'pending')
  const others = data.mentors.filter((m) => m.status !== 'pending')

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2"><HandHeart className="w-6 h-6 text-primary-600" />Mentoring</h1>
          <p className="text-sm text-gray-500">Alumni, industry mentors, placed seniors and faculty advisers who give students 15 minutes and answer their questions.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {isMentor && <Link to="/mentor" className={ghostBtn}>My mentor inbox</Link>}
          {data.can_manage && (
            <>
              <button onClick={() => setAdding('faculty')} className={ghostBtn}><UserPlus className="w-4 h-4" />Add faculty adviser</button>
              <button onClick={() => setAdding('external')} className={primaryBtn}><Plus className="w-4 h-4" />Invite a mentor</button>
            </>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          ['Active mentors', data.stats.active],
          ['Awaiting approval', data.stats.pending],
          ['Sessions held (30 days)', s30.completed ?? 0],
          ['Average rating', data.stats.average_rating != null ? `${data.stats.average_rating}/5` : '—'],
          ['Unanswered questions', data.stats.unanswered_questions],
        ].map(([label, value]) => (
          <div key={label as string} className="bg-white rounded-xl border border-gray-200 px-4 py-3">
            <p className="text-xl font-bold text-gray-900">{value}</p>
            <p className="text-xs text-gray-500">{label}</p>
          </div>
        ))}
      </div>

      <div className="flex gap-1 border-b border-gray-200">
        {([['roster', 'Mentors'], ['questions', 'Q&A moderation']] as const).map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} className={cn('px-3 py-2.5 text-sm font-medium border-b-2', tab === id ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-500 hover:text-gray-800')}>{label}</button>
        ))}
      </div>

      {tab === 'questions' ? <Moderation canManage={data.can_manage} /> : (
        <>
          {pending.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-sm font-semibold text-gray-700">Seniors who volunteered</h2>
              {pending.map((m) => (
                <MentorRow key={m.id} m={m}>
                  {data.can_manage && (
                    <>
                      <button onClick={() => setStatus(m, 'declined')} className={ghostBtn}><X className="w-4 h-4" />Decline</button>
                      <button onClick={() => setStatus(m, 'active')} className={primaryBtn}><Check className="w-4 h-4" />Approve</button>
                    </>
                  )}
                </MentorRow>
              ))}
            </section>
          )}
          {others.length === 0 && pending.length === 0 ? (
            <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-400">
              No mentors yet. Invite alumni working at the companies your students target. They're the most valuable mentors you can add.
            </div>
          ) : (
            <section className="space-y-2">
              {others.map((m) => (
                <MentorRow key={m.id} m={m}>
                  {data.can_manage && (
                    <>
                      {m.invite_pending && <button onClick={() => resend(m)} className={ghostBtn}><Mail className="w-4 h-4" />Resend invite</button>}
                      {m.status === 'active'
                        ? <button onClick={() => setStatus(m, 'paused')} className={ghostBtn}><Pause className="w-4 h-4" />Pause</button>
                        : <button onClick={() => setStatus(m, 'active')} className={ghostBtn}><Play className="w-4 h-4" />Activate</button>}
                    </>
                  )}
                </MentorRow>
              ))}
            </section>
          )}
        </>
      )}

      {adding === 'external' && <InviteModal groups={data.groups} onClose={() => setAdding(null)} onDone={() => { load() }} />}
      {adding === 'faculty' && <FacultyModal groups={data.groups} onClose={() => setAdding(null)} onDone={() => { setAdding(null); load() }} />}
    </div>
  )
}

function MentorRow({ m, children }: { m: StaffMentor; children?: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col sm:flex-row sm:items-center gap-3">
      <div className="flex-1 min-w-0 space-y-1">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-gray-900">{m.name}</span>
          <KindBadge kind={m.kind} />
          <span className={cn('px-2 py-0.5 rounded-full text-[11px] font-medium capitalize', STATUS_STYLE[m.status])}>{m.status}</span>
          {m.invite_pending && <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-700">Invite not accepted</span>}
        </div>
        <p className="text-sm text-gray-600">{[m.designation, m.company].filter(Boolean).join(' at ') || '—'}{m.email && <span className="text-gray-400"> · {m.email}</span>}</p>
        <p className="text-xs text-gray-400 flex items-center gap-3 flex-wrap">
          <span>{m.sessions} completed · {m.open_sessions} open of {m.weekly_capacity}</span>
          {m.rating != null && <span className="flex items-center gap-1"><Star className="w-3 h-3 text-amber-500 fill-amber-400" />{m.rating}</span>}
          {m.groups.length > 0 && <span className="flex items-center gap-1"><MessagesSquare className="w-3 h-3" />{m.groups.join(', ')}</span>}
        </p>
        <Chips items={m.expertise} />
      </div>
      <div className="flex flex-wrap gap-2 shrink-0">{children}</div>
    </div>
  )
}

const EMPTY = { full_name: '', email: '', kind: 'alumni', company: '', designation: '', graduation_year: '', branch: '', expertise: '', linkedin_url: '' }

function InviteModal({ groups, onClose, onDone }: { groups: string[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [form, setForm] = useState(EMPTY)
  const [picked, setPicked] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [invite, setInvite] = useState<{ url: string; email: string; email_status: string } | null>(null)
  const set = (k: keyof typeof EMPTY, v: string) => setForm({ ...form, [k]: v })

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (form.full_name.trim().length < 2 || !form.email.includes('@')) { setError('Name and email are required.'); return }
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/mentoring', {
        ...form, groups: picked,
        graduation_year: form.graduation_year ? Number(form.graduation_year) : null,
        linkedin_url: form.linkedin_url || null,
      })
      setInvite(data.invite)
      onDone()
    } catch (err) {
      setError(apiError(err, 'Could not add this mentor.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={!invite && JSON.stringify(form) !== JSON.stringify(EMPTY)} panelClassName="w-full max-w-lg max-h-[90vh] overflow-y-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 sticky top-0 bg-white">
        <ModalTitle>{invite ? 'Mentor invited' : 'Invite a mentor'}</ModalTitle>
        <ModalClose />
      </div>
      {invite ? (
        <div className="p-6 space-y-4">
          <p className="text-sm text-gray-700">
            {invite.email_status === 'sent'
              ? `We emailed a setup link to ${invite.email}.`
              : `Email isn't set up, so send this setup link to ${invite.email} yourself.`}
          </p>
          <div className="flex gap-2">
            <input readOnly value={invite.url} className={cn(inputClass, 'bg-gray-50')} onFocus={(e) => e.currentTarget.select()} />
            <button onClick={() => { navigator.clipboard?.writeText(invite.url); toast.success('Link copied') }} className={primaryBtn}><Copy className="w-4 h-4" /></button>
          </div>
          <p className="text-xs text-gray-400">After setting a password they sign in on your college's address with their email, and land in the mentor workspace. They never see the staff app.</p>
          <div className="flex justify-end"><button onClick={onClose} className={primaryBtn}>Done</button></div>
        </div>
      ) : (
        <form onSubmit={submit} className="p-6 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Full name *</span>
              <input value={form.full_name} onChange={(e) => set('full_name', e.target.value)} className={inputClass} /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Email *</span>
              <input type="email" value={form.email} onChange={(e) => set('email', e.target.value)} className={inputClass} /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Type</span>
              <select value={form.kind} onChange={(e) => set('kind', e.target.value)} className={inputClass}>
                <option value="alumni">Alumni</option><option value="industry">Industry mentor</option>
              </select></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Graduation year</span>
              <input type="number" value={form.graduation_year} onChange={(e) => set('graduation_year', e.target.value)} className={inputClass} /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Company</span>
              <input value={form.company} onChange={(e) => set('company', e.target.value)} className={inputClass} /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Designation</span>
              <input value={form.designation} onChange={(e) => set('designation', e.target.value)} className={inputClass} /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Branch</span>
              <input value={form.branch} onChange={(e) => set('branch', e.target.value)} className={inputClass} placeholder="e.g. CSE" /></label>
            <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">LinkedIn</span>
              <input value={form.linkedin_url} onChange={(e) => set('linkedin_url', e.target.value)} className={inputClass} placeholder="https://..." /></label>
          </div>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Expertise</span>
            <input value={form.expertise} onChange={(e) => set('expertise', e.target.value)} className={inputClass} placeholder="e.g. Backend, system design, interviewing" /></label>
          <GroupPicker groups={groups} picked={picked} onChange={setPicked} />
          <p className="text-xs text-gray-400">They get a mentor account that only opens their mentoring inbox. They can fill in the rest of their profile themselves.</p>
          {error && <ErrorNote text={error} />}
          <div className="flex justify-end gap-2"><ModalCancelButton /><button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Inviting...' : 'Send invite'}</button></div>
        </form>
      )}
    </Modal>
  )
}

function GroupPicker({ groups, picked, onChange }: { groups: string[]; picked: string[]; onChange: (g: string[]) => void }) {
  return (
    <fieldset>
      <legend className="text-xs font-medium text-gray-500 mb-1">Q&A groups</legend>
      <div className="flex flex-wrap gap-1.5">
        {groups.map((g) => (
          <label key={g} className={cn('px-2.5 py-1 rounded-full text-xs border cursor-pointer', picked.includes(g) ? 'bg-primary-50 border-primary-300 text-primary-700' : 'border-gray-200 text-gray-600')}>
            <input type="checkbox" className="sr-only" checked={picked.includes(g)}
              onChange={(e) => onChange(e.target.checked ? [...picked, g].slice(0, 6) : picked.filter((x) => x !== g))} />
            {g}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function FacultyModal({ groups, onClose, onDone }: { groups: string[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [staff, setStaff] = useState<User[]>([])
  const [userId, setUserId] = useState('')
  const [expertise, setExpertise] = useState('')
  const [picked, setPicked] = useState<string[]>(['General'])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get<User[]>('/users', { params: { limit: 200 } }).then((r) => setStaff(r.data.filter((u) => u.is_active))).catch(() => {})
  }, [])
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!userId) { setError('Pick a member of staff.'); return }
    setBusy(true)
    try {
      await api.post('/mentoring/faculty', { user_id: Number(userId), expertise, groups: picked })
      toast.success('Faculty adviser added')
      onDone()
    } catch (err) {
      setError(apiError(err, 'Could not add.'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal onClose={onClose} panelClassName="w-full max-w-md">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200"><ModalTitle>Add a faculty adviser</ModalTitle><ModalClose /></div>
      <form onSubmit={submit} className="p-6 space-y-3">
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Staff member</span>
          <select value={userId} onChange={(e) => setUserId(e.target.value)} className={inputClass}>
            <option value="">Choose...</option>
            {staff.map((u) => <option key={u.id} value={u.id}>{u.full_name} · {u.role.replace(/_/g, ' ')}</option>)}
          </select></label>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Expertise</span>
          <input value={expertise} onChange={(e) => setExpertise(e.target.value)} className={inputClass} placeholder="e.g. Higher studies abroad, GATE" /></label>
        <GroupPicker groups={groups} picked={picked} onChange={setPicked} />
        <p className="text-xs text-gray-400">They keep their staff account and open their mentor inbox from this page.</p>
        {error && <ErrorNote text={error} />}
        <div className="flex justify-end gap-2"><ModalCancelButton /><button type="submit" disabled={busy} className={primaryBtn}>Add</button></div>
      </form>
    </Modal>
  )
}

function Moderation({ canManage }: { canManage: boolean }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [rows, setRows] = useState<MentorQuestionItem[] | null>(null)
  const load = () => api.get<MentorQuestionItem[]>('/mentoring/questions').then((r) => setRows(r.data)).catch(() => setRows([]))
  useEffect(() => { load() }, [])
  const del = async (kind: 'questions' | 'answers', id: number) => {
    if (!(await confirm({ title: `Remove this ${kind === 'questions' ? 'question' : 'answer'}?`, message: 'It is deleted for everyone. This cannot be undone.', confirmLabel: 'Remove', tone: 'danger' }))) return
    try {
      await api.delete(`/mentoring/${kind}/${id}`)
      load()
    } catch (err) {
      toast.error(apiError(err, 'Could not remove.'))
    }
  }
  if (!rows) return <p className="text-center py-6 text-gray-400">Loading...</p>
  if (!rows.length) return <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-sm text-gray-400">No questions yet.</div>
  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">You see who asked, even on anonymous questions. Students and mentors don't.</p>
      {rows.map((q) => (
        <QuestionThread key={q.id} q={q}
          onDelete={canManage ? () => del('questions', q.id) : undefined}
          onDeleteAnswer={canManage ? (id) => del('answers', id) : undefined} />
      ))}
    </div>
  )
}
