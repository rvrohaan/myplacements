import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { HandHeart, Inbox, MessagesSquare, UserRound, LogOut, ArrowLeft, Check, X, Video, ExternalLink, Pause, Play } from 'lucide-react'
import api from '@/lib/api'
import type { MentoringSession, MentorMe, MentorQuestionItem } from '@/types'
import { cn, timeAgo } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'
import { Chips, KindBadge, QuestionThread, SessionWhen, StatusBadge, ghostBtn, inputClass, primaryBtn } from './mentoring-ui'

type Tab = 'sessions' | 'questions' | 'profile'

/**
 * The mentor's own workspace. Reached by every kind of mentor: an invited
 * alumnus (whose only home it is), a placed senior from the student portal, and
 * a faculty adviser from the staff app - hence the "back" link by role.
 */
export default function MentorWorkspace() {
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const [me, setMe] = useState<MentorMe | null>(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<Tab>('sessions')

  const loadMe = () => api.get<MentorMe>('/mentor/me').then((r) => setMe(r.data)).catch((e) =>
    setError(apiError(e, 'Could not load your mentor profile.')))
  useEffect(() => { loadMe() }, [])

  const back = user?.role === 'student' ? '/portal' : user?.role === 'mentor' ? null : '/dashboard'

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white/70 backdrop-blur-md border-b border-gray-200/80 sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-4 flex items-center justify-between h-14">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-gradient-to-br from-emerald-500 to-teal-500 rounded-lg flex items-center justify-center shadow-sm">
              <HandHeart className="w-5 h-5 text-white" />
            </div>
            <div className="leading-tight">
              <p className="text-sm font-semibold text-gray-900">Mentor Workspace</p>
              <p className="text-[11px] text-gray-500">MyPlacement.AI</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {back && <Link to={back} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800"><ArrowLeft className="w-4 h-4" /><span className="hidden sm:inline">Back</span></Link>}
            <span className="text-sm text-gray-600 hidden sm:inline">{user?.full_name}</span>
            <button onClick={() => { logout(); navigate('/login') }} className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-red-600">
              <LogOut className="w-4 h-4" /><span className="hidden sm:inline">Log out</span>
            </button>
          </div>
        </div>
        <nav className="max-w-5xl mx-auto px-4 flex gap-1 overflow-x-auto">
          {([
            { id: 'sessions', label: 'Requests & sessions', icon: Inbox, badge: me?.waiting_requests },
            { id: 'questions', label: 'Questions', icon: MessagesSquare, badge: me?.unanswered_in_my_groups },
            { id: 'profile', label: 'My profile', icon: UserRound, badge: 0 },
          ] as const).map(({ id, label, icon: Icon, badge }) => (
            <button key={id} onClick={() => setTab(id)} aria-current={tab === id ? 'page' : undefined}
              className={cn('flex items-center gap-1.5 px-3 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap',
                tab === id ? 'border-emerald-600 text-emerald-700' : 'border-transparent text-gray-500 hover:text-gray-800')}>
              <Icon className="w-4 h-4" />{label}
              {!!badge && <span className="ml-1 min-w-[18px] h-[18px] px-1 flex items-center justify-center rounded-full bg-emerald-600 text-white text-[11px] font-semibold">{badge}</span>}
            </button>
          ))}
        </nav>
      </header>
      <main className="max-w-5xl mx-auto px-4 py-6 space-y-5">
        {error ? (
          <div className="bg-white rounded-xl border border-gray-200 p-8 text-center space-y-2">
            <p className="font-medium text-gray-800">This page is for mentors</p>
            <p className="text-sm text-gray-500">{error}</p>
          </div>
        ) : !me ? <p className="text-center py-20 text-gray-400">Loading...</p> : (
          <>
            {me.status === 'paused' && (
              <div className="px-4 py-3 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 text-sm">
                Your profile is paused: students can't find you or send new requests. Reactivate it under My profile.
              </div>
            )}
            {tab === 'sessions' && <Sessions onChange={loadMe} />}
            {tab === 'questions' && <Questions me={me} onChange={loadMe} />}
            {tab === 'profile' && <Profile me={me} onSaved={setMe} />}
          </>
        )}
      </main>
    </div>
  )
}

function Sessions({ onChange }: { onChange: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [rows, setRows] = useState<MentoringSession[] | null>(null)
  const [accepting, setAccepting] = useState<MentoringSession | null>(null)
  const load = () => api.get<MentoringSession[]>('/mentor/sessions').then((r) => setRows(r.data)).catch(() => setRows([]))
  useEffect(() => { load() }, [])

  const act = async (s: MentoringSession, action: 'decline' | 'complete' | 'no-show', note?: string) => {
    try {
      await api.post(`/mentor/sessions/${s.id}/${action}`, action === 'no-show' ? undefined : { note })
      load()
      onChange()
    } catch (err) {
      toast.error(apiError(err, 'Could not update the session.'))
    }
  }
  const decline = async (s: MentoringSession) => {
    if (!(await confirm({ title: 'Decline this request?', message: `${s.student?.name} will see it was declined.`, confirmLabel: 'Decline', tone: 'warning' }))) return
    act(s, 'decline')
  }

  if (!rows) return <p className="text-center py-10 text-gray-400">Loading...</p>
  if (rows.length === 0) return <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-400">No requests yet. Students will find you in the mentor directory.</div>

  return (
    <div className="space-y-3">
      {rows.map((s) => (
        <div key={s.id} className={cn('bg-white rounded-xl border p-4 space-y-3', s.status === 'requested' ? 'border-emerald-300' : 'border-gray-200')}>
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="font-semibold text-gray-900">{s.student?.name}</p>
              <p className="text-xs text-gray-500">
                {s.student?.branch} · Batch {s.student?.batch_year}
                {!!s.student?.targets.length && ` · aiming for ${s.student.targets.join(', ')}`}
              </p>
              {s.student?.passport_path && (
                <a href={s.student.passport_path} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-primary-600 hover:underline">
                  <ExternalLink className="w-3 h-3" />Placement passport
                </a>
              )}
            </div>
            <StatusBadge status={s.status} label={s.status === 'requested' ? 'Needs your reply' : undefined} />
          </div>
          <p className="text-sm text-gray-700"><span className="font-medium">{s.topic}:</span> {s.message}</p>
          {s.preferred_times && <p className="text-xs text-gray-500">Free: {s.preferred_times}</p>}
          {s.status === 'scheduled' && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg bg-blue-50 px-3 py-2">
              <SessionWhen at={s.scheduled_at} minutes={s.duration_minutes} />
              {s.meeting_link && <a href={s.meeting_link} target="_blank" rel="noopener noreferrer" className={cn(primaryBtn, 'py-1.5')}><Video className="w-4 h-4" />Join</a>}
            </div>
          )}
          {s.mentor_note && <p className="text-xs text-gray-500 italic">Your note: {s.mentor_note}</p>}
          {s.rating && <p className="text-xs text-gray-500">Rated {s.rating}/5{s.feedback && `: “${s.feedback}”`}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-gray-400 mr-auto">Received {timeAgo(s.created_at)}</span>
            {s.status === 'requested' && (
              <>
                <button onClick={() => decline(s)} className={ghostBtn}><X className="w-4 h-4" />Decline</button>
                <button onClick={() => setAccepting(s)} className={primaryBtn}><Check className="w-4 h-4" />Accept & schedule</button>
              </>
            )}
            {s.status === 'scheduled' && (
              <>
                <button onClick={() => setAccepting(s)} className={ghostBtn}>Reschedule</button>
                <button onClick={() => act(s, 'no-show')} className={ghostBtn}>They didn't join</button>
                <button onClick={() => act(s, 'complete')} className={primaryBtn}><Check className="w-4 h-4" />Mark done</button>
              </>
            )}
          </div>
        </div>
      ))}
      {accepting && <AcceptModal s={accepting} onClose={() => setAccepting(null)} onDone={() => { setAccepting(null); load(); onChange() }} />}
    </div>
  )
}

function toLocalInput(iso?: string | null): string {
  if (!iso) return ''
  const d = new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function AcceptModal({ s, onClose, onDone }: { s: MentoringSession; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [when, setWhen] = useState(toLocalInput(s.scheduled_at))
  const [link, setLink] = useState(s.meeting_link ?? '')
  const [minutes, setMinutes] = useState(s.duration_minutes || 15)
  const [note, setNote] = useState(s.mentor_note ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!when) { setError('Pick a date and time.'); return }
    if (!/^https?:\/\//.test(link.trim())) { setError('Paste a meeting link that starts with https:// (Google Meet, Zoom, Teams...).'); return }
    setBusy(true)
    setError('')
    try {
      await api.post(`/mentor/sessions/${s.id}/accept`, {
        scheduled_at: new Date(when).toISOString(), meeting_link: link.trim(), duration_minutes: minutes, note,
      })
      toast.success(`Scheduled with ${s.student?.name}`)
      onDone()
    } catch (err) {
      setError(apiError(err, 'Could not schedule.'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal onClose={onClose} panelClassName="w-full max-w-md">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>{s.status === 'scheduled' ? 'Reschedule' : 'Schedule'} with {s.student?.name}</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={submit} className="p-6 space-y-4">
        {s.preferred_times && <p className="text-xs text-gray-500">They said they're free: {s.preferred_times}</p>}
        <div className="grid grid-cols-3 gap-3">
          <label className="col-span-2 block"><span className="block text-xs font-medium text-gray-500 mb-1">When *</span>
            <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} className={inputClass} /></label>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Minutes</span>
            <select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} className={inputClass}>{[15, 20, 30].map((m) => <option key={m}>{m}</option>)}</select></label>
        </div>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Meeting link *</span>
          <input value={link} onChange={(e) => setLink(e.target.value)} className={inputClass} placeholder="https://meet.google.com/..." /></label>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">A note for them</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000} className={inputClass} placeholder="e.g. Bring two questions about your resume." /></label>
        {error && <ErrorNote text={error} />}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Saving...' : 'Confirm'}</button>
        </div>
      </form>
    </Modal>
  )
}

function Questions({ me, onChange }: { me: MentorMe; onChange: () => void }) {
  const toast = useToast()
  const [scope, setScope] = useState<'mine' | 'all'>(me.groups.length ? 'mine' : 'all')
  const [rows, setRows] = useState<MentorQuestionItem[] | null>(null)
  const [drafts, setDrafts] = useState<Record<number, string>>({})
  const load = () => api.get<MentorQuestionItem[]>('/mentor/questions', { params: { scope } }).then((r) => setRows(r.data)).catch(() => setRows([]))
  useEffect(() => { load() }, [scope]) // eslint-disable-line react-hooks/exhaustive-deps

  const answer = async (q: MentorQuestionItem) => {
    const body = (drafts[q.id] || '').trim()
    if (body.length < 10) { toast.error('Write at least a sentence or two.'); return }
    try {
      await api.post(`/mentor/questions/${q.id}/answers`, { body })
      setDrafts({ ...drafts, [q.id]: '' })
      load()
      onChange()
    } catch (err) {
      toast.error(apiError(err, 'Could not post your answer.'))
    }
  }
  const removeAnswer = async (id: number) => {
    await api.delete(`/mentor/answers/${id}`).catch(() => {})
    load()
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        {(['mine', 'all'] as const).map((s) => (
          <button key={s} onClick={() => setScope(s)} className={cn('px-3 py-1.5 rounded-full text-sm border', scope === s ? 'bg-emerald-600 border-emerald-600 text-white' : 'border-gray-200 text-gray-600')}>
            {s === 'mine' ? 'My groups' : 'All groups'}
          </button>
        ))}
        {scope === 'mine' && !me.groups.length && <span className="text-xs text-gray-400">Pick your groups under My profile.</span>}
      </div>
      {!rows ? <p className="text-center py-6 text-gray-400">Loading...</p> : rows.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-sm text-gray-400">No questions here yet.</div>
      ) : rows.map((q) => (
        <QuestionThread key={q.id} q={q}
          onDeleteAnswer={removeAnswer} ownMentorId={me.id}
          answerSlot={me.status === 'active' && (
            <div className="flex gap-2 pt-1">
              <textarea value={drafts[q.id] ?? ''} onChange={(e) => setDrafts({ ...drafts, [q.id]: e.target.value })} rows={2} maxLength={3000}
                className={inputClass} placeholder={q.answered_by_me ? 'Add to your answer...' : 'Share what worked for you...'} aria-label={`Answer: ${q.title}`} />
              <button onClick={() => answer(q)} className={cn(primaryBtn, 'self-end')}>Answer</button>
            </div>
          )}
        />
      ))}
    </div>
  )
}

function Profile({ me, onSaved }: { me: MentorMe; onSaved: (m: MentorMe) => void }) {
  const toast = useToast()
  const [form, setForm] = useState({
    company: me.company ?? '', designation: me.designation ?? '', expertise: me.expertise.join(', '),
    bio: me.bio ?? '', availability: me.availability ?? '', linkedin_url: me.linkedin_url ?? '',
    weekly_capacity: me.weekly_capacity, groups: me.groups,
  })
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof form, v: unknown) => setForm({ ...form, [k]: v })

  const save = async (extra: Record<string, unknown> = {}) => {
    setBusy(true)
    try {
      const { data } = await api.put<MentorMe>('/mentor/me', { ...form, linkedin_url: form.linkedin_url || null, ...extra })
      onSaved(data)
      toast.success('Saved')
    } catch (err) {
      toast.error(apiError(err, 'Could not save.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2"><KindBadge kind={me.kind} />
          <span className="text-sm text-gray-600">{me.sessions} session{me.sessions === 1 ? '' : 's'} completed{me.rating != null && ` · rated ${me.rating}/5`}</span></div>
        <button onClick={() => save({ status: me.status === 'active' ? 'paused' : 'active' })} disabled={busy} className={ghostBtn}>
          {me.status === 'active' ? <><Pause className="w-4 h-4" />Pause mentoring</> : <><Play className="w-4 h-4" />Reactivate</>}
        </button>
      </div>
      <form onSubmit={(e) => { e.preventDefault(); save() }} className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <p className="text-sm text-gray-500">Students see this profile. Your email address is never shown to them.</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Company</span>
            <input value={form.company} onChange={(e) => set('company', e.target.value)} maxLength={120} className={inputClass} /></label>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Designation</span>
            <input value={form.designation} onChange={(e) => set('designation', e.target.value)} maxLength={120} className={inputClass} /></label>
        </div>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Expertise (comma-separated)</span>
          <input value={form.expertise} onChange={(e) => set('expertise', e.target.value)} maxLength={500} className={inputClass} /></label>
        <Chips items={form.expertise.split(',').map((x) => x.trim()).filter(Boolean)} />
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">About you</span>
          <textarea value={form.bio} onChange={(e) => set('bio', e.target.value)} rows={4} maxLength={1500} className={inputClass} /></label>
        <fieldset>
          <legend className="text-xs font-medium text-gray-500 mb-1">Groups you answer questions in (up to 6)</legend>
          <div className="flex flex-wrap gap-2">
            {me.all_groups.map((g) => (
              <label key={g} className={cn('px-3 py-1.5 rounded-full text-sm border cursor-pointer', form.groups.includes(g) ? 'bg-emerald-50 border-emerald-300 text-emerald-700' : 'border-gray-200 text-gray-600')}>
                <input type="checkbox" className="sr-only" checked={form.groups.includes(g)}
                  onChange={(e) => set('groups', e.target.checked ? [...form.groups, g].slice(0, 6) : form.groups.filter((x) => x !== g))} />
                {g}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="block sm:col-span-2"><span className="block text-xs font-medium text-gray-500 mb-1">When are you usually free?</span>
            <input value={form.availability} onChange={(e) => set('availability', e.target.value)} maxLength={200} className={inputClass} /></label>
          <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">Sessions at a time</span>
            <input type="number" min={0} max={20} value={form.weekly_capacity} onChange={(e) => set('weekly_capacity', Number(e.target.value))} className={inputClass} /></label>
        </div>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">LinkedIn</span>
          <input value={form.linkedin_url} onChange={(e) => set('linkedin_url', e.target.value)} maxLength={300} className={inputClass} placeholder="https://linkedin.com/in/..." /></label>
        <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Saving...' : 'Save profile'}</button>
      </form>
      {me.email && <p className="text-xs text-gray-400">Signed in as {me.email}</p>}
    </div>
  )
}
