import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Users, Sparkles, Send, Star, HandHeart, MessagesSquare, CalendarClock, Video } from 'lucide-react'
import api from '@/lib/api'
import type { DirectoryMentor, MentoringSession, MentorQuestionItem } from '@/types'
import { cn, timeAgo } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import {
  Chips, MentorHeader, QuestionThread, SessionWhen, StatusBadge, ghostBtn, inputClass, primaryBtn,
} from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

type Tab = 'find' | 'sessions' | 'groups' | 'give'

export default function Mentoring() {
  const [tab, setTab] = useState<Tab>('find')
  const [volunteer, setVolunteer] = useState<{ eligible: boolean; status: string | null; groups: string[] } | null>(null)

  useEffect(() => {
    api.get('/portal/mentoring/volunteer').then((r) => setVolunteer(r.data)).catch(() => {})
  }, [])

  const tabs: { id: Tab; label: string; icon: typeof Users }[] = [
    { id: 'find', label: 'Find a mentor', icon: Users },
    { id: 'sessions', label: 'My sessions', icon: CalendarClock },
    { id: 'groups', label: 'Q&A groups', icon: MessagesSquare },
    ...(volunteer?.eligible ? [{ id: 'give' as Tab, label: 'Mentor juniors', icon: HandHeart }] : []),
  ]

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Users className="w-6 h-6 text-primary-600" /> Mentoring
        </h1>
        <p className="text-sm text-gray-500">15-minute conversations with alumni, industry mentors, placed seniors and faculty advisers.</p>
      </div>
      <div className="flex gap-1 border-b border-gray-200 overflow-x-auto">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button key={id} onClick={() => setTab(id)} aria-current={tab === id ? 'page' : undefined}
            className={cn('flex items-center gap-1.5 px-3 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap transition-colors',
              tab === id ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-500 hover:text-gray-800')}>
            <Icon className="w-4 h-4" />{label}
          </button>
        ))}
      </div>
      {tab === 'find' && <FindMentor onRequested={() => setTab('sessions')} />}
      {tab === 'sessions' && <MySessions />}
      {tab === 'groups' && <Groups />}
      {tab === 'give' && volunteer && <Volunteer state={volunteer} onDone={setVolunteer} />}
    </div>
  )
}

// --- find --------------------------------------------------------------------

function FindMentor({ onRequested }: { onRequested: () => void }) {
  const [data, setData] = useState<{ mentors: DirectoryMentor[]; topics: string[]; open_requests: number; max_open_requests: number } | null>(null)
  const [error, setError] = useState('')
  const [booking, setBooking] = useState<DirectoryMentor | null>(null)
  const [query, setQuery] = useState('')

  useEffect(() => {
    api.get('/portal/mentoring/mentors').then((r) => setData(r.data)).catch((e) => setError(apiError(e, 'Could not load mentors.')))
  }, [])

  if (error) return <ErrorNote text={error} />
  if (!data) return <p className="text-center py-10 text-gray-400">Loading mentors...</p>
  if (data.mentors.length === 0) {
    return <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-400">Your placement cell hasn't added mentors yet. Check back soon.</div>
  }
  const q = query.trim().toLowerCase()
  const shown = q
    ? data.mentors.filter((m) => [m.name, m.company, m.designation, ...m.expertise, ...m.groups].join(' ').toLowerCase().includes(q))
    : data.mentors
  const atLimit = data.open_requests >= data.max_open_requests

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by company, role or skill"
          className={cn(inputClass, 'max-w-sm')} aria-label="Search mentors" />
        <p className="text-xs text-gray-500">{data.open_requests} of {data.max_open_requests} open requests used</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {shown.map((m) => (
          <div key={m.id} className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col gap-3">
            <MentorHeader m={m} />
            {m.reasons.length > 0 && (
              <div className="space-y-0.5">
                {m.reasons.map((r) => (
                  <p key={r} className="flex items-start gap-1.5 text-xs text-primary-700"><Sparkles className="w-3.5 h-3.5 shrink-0 mt-px" />{r}</p>
                ))}
              </div>
            )}
            {m.bio && <p className="text-sm text-gray-600 line-clamp-3">{m.bio}</p>}
            <Chips items={m.expertise} />
            {m.availability && <p className="text-xs text-gray-400">Usually free: {m.availability}</p>}
            <button onClick={() => setBooking(m)} disabled={m.requested || !!m.full || atLimit} className={cn(primaryBtn, 'mt-auto')}
              title={atLimit && !m.requested ? 'You have the maximum number of open requests' : undefined}>
              <Send className="w-4 h-4" />
              {m.requested ? 'Request sent: see My sessions' : m.full ? 'Fully booked right now' : 'Request a 15-min session'}
            </button>
          </div>
        ))}
      </div>
      {booking && (
        <RequestModal mentor={booking} topics={data.topics} onClose={() => setBooking(null)}
          onSent={() => { setBooking(null); onRequested() }} />
      )}
    </div>
  )
}

function RequestModal({ mentor, topics, onClose, onSent }: { mentor: DirectoryMentor; topics: string[]; onClose: () => void; onSent: () => void }) {
  const toast = useToast()
  const [topic, setTopic] = useState(topics[0])
  const [message, setMessage] = useState('')
  const [times, setTimes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const send = async (e: React.FormEvent) => {
    e.preventDefault()
    if (message.trim().length < 20) {
      setError('Tell them a little more: what you want to get out of the 15 minutes.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/portal/mentoring/sessions', { mentor_id: mentor.id, topic, message, preferred_times: times })
      toast.success(`Request sent to ${mentor.name}`)
      onSent()
    } catch (err) {
      setError(apiError(err, 'Could not send your request.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={!!message.trim()} panelClassName="w-full max-w-lg max-h-[90vh] overflow-y-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>Request a session with {mentor.name}</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={send} className="p-6 space-y-4">
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Topic</span>
          <select value={topic} onChange={(e) => setTopic(e.target.value)} className={inputClass}>
            {topics.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">What would you like to ask? *</span>
          <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={5} maxLength={1500} className={inputClass}
            placeholder="Introduce yourself in a line, then say what you'd like help with. Specific questions get the most useful answers." />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">When are you free?</span>
          <input value={times} onChange={(e) => setTimes(e.target.value)} maxLength={200} className={inputClass}
            placeholder="e.g. Weekdays after 5 pm, Saturday morning" />
        </label>
        <p className="text-xs text-gray-400">{mentor.name} sees your name, branch, batch, target roles and your placement passport link if you share one. Never your CGPA.</p>
        {error && <ErrorNote text={error} />}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}><Send className="w-4 h-4" />{busy ? 'Sending...' : 'Send request'}</button>
        </div>
      </form>
    </Modal>
  )
}

// --- sessions ------------------------------------------------------------------

function MySessions() {
  const toast = useToast()
  const confirm = useConfirm()
  const [rows, setRows] = useState<MentoringSession[] | null>(null)
  const load = () => api.get<MentoringSession[]>('/portal/mentoring/sessions').then((r) => setRows(r.data)).catch(() => setRows([]))
  useEffect(() => { load() }, [])

  const cancel = async (s: MentoringSession) => {
    if (!(await confirm({ title: 'Cancel this session?', message: `${s.mentor?.name} will see it as cancelled.`, confirmLabel: 'Cancel session', tone: 'warning', cancelLabel: 'Keep it' }))) return
    try {
      await api.post(`/portal/mentoring/sessions/${s.id}/cancel`)
      load()
    } catch (err) {
      toast.error(apiError(err, 'Could not cancel.'))
    }
  }

  if (!rows) return <p className="text-center py-10 text-gray-400">Loading...</p>
  if (rows.length === 0) return <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-400">No sessions yet. Find a mentor and send your first request.</div>

  return (
    <div className="space-y-3">
      {rows.map((s) => (
        <div key={s.id} className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
          <div className="flex items-start justify-between gap-3">
            {s.mentor && <MentorHeader m={s.mentor} />}
            <StatusBadge status={s.status} />
          </div>
          <p className="text-sm text-gray-700"><span className="font-medium">{s.topic}:</span> {s.message}</p>
          {s.status === 'scheduled' && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg bg-blue-50 px-3 py-2">
              <SessionWhen at={s.scheduled_at} minutes={s.duration_minutes} />
              {s.meeting_link && (
                <a href={s.meeting_link} target="_blank" rel="noopener noreferrer" className={cn(primaryBtn, 'py-1.5')}><Video className="w-4 h-4" />Join</a>
              )}
            </div>
          )}
          {s.mentor_note && <p className="text-sm text-gray-600 italic">“{s.mentor_note}”</p>}
          <div className="flex flex-wrap items-center gap-2 text-xs text-gray-400">
            Requested {timeAgo(s.created_at)}
            {(s.status === 'requested' || s.status === 'scheduled') && (
              <button onClick={() => cancel(s)} className={cn(ghostBtn, 'ml-auto')}>Cancel</button>
            )}
          </div>
          {s.status === 'completed' && <RateBox s={s} onSaved={load} />}
        </div>
      ))}
    </div>
  )
}

function RateBox({ s, onSaved }: { s: MentoringSession; onSaved: () => void }) {
  const toast = useToast()
  const [rating, setRating] = useState(s.rating ?? 0)
  const [feedback, setFeedback] = useState(s.feedback ?? '')
  const [busy, setBusy] = useState(false)
  if (s.rating) {
    return <p className="text-xs text-gray-500 flex items-center gap-1">You rated this {s.rating}<Star className="w-3.5 h-3.5 text-amber-500 fill-amber-400" />{s.feedback && ` · “${s.feedback}”`}</p>
  }
  const save = async () => {
    setBusy(true)
    try {
      await api.post(`/portal/mentoring/sessions/${s.id}/rate`, { rating, feedback })
      toast.success('Thanks for the feedback')
      onSaved()
    } catch (err) {
      toast.error(apiError(err, 'Could not save your rating.'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="border-t border-gray-100 pt-3 space-y-2">
      <p className="text-xs font-medium text-gray-600">How useful was it?</p>
      <div className="flex gap-1" role="radiogroup" aria-label="Rating">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={rating === n} aria-label={`${n} star${n > 1 ? 's' : ''}`} onClick={() => setRating(n)}>
            <Star className={cn('w-6 h-6', n <= rating ? 'text-amber-500 fill-amber-400' : 'text-gray-300')} />
          </button>
        ))}
      </div>
      <input value={feedback} onChange={(e) => setFeedback(e.target.value)} maxLength={1000} className={inputClass} placeholder="Anything you'd like to tell them? (optional)" />
      <button onClick={save} disabled={!rating || busy} className={primaryBtn}>Submit</button>
    </div>
  )
}

// --- Q&A groups ---------------------------------------------------------------------

function Groups() {
  const toast = useToast()
  const confirm = useConfirm()
  const [groups, setGroups] = useState<{ group: string; questions: number; mentors: number; yours: boolean }[]>([])
  const [group, setGroup] = useState('')
  const [questions, setQuestions] = useState<MentorQuestionItem[] | null>(null)
  const [asking, setAsking] = useState(false)

  useEffect(() => {
    api.get('/portal/mentoring/groups').then((r) => {
      setGroups(r.data)
      const mine = r.data.find((g: { yours: boolean }) => g.yours)
      setGroup(mine ? mine.group : '')
    }).catch(() => {})
  }, [])

  const load = () => api.get<MentorQuestionItem[]>('/portal/mentoring/questions', { params: group ? { group } : {} })
    .then((r) => setQuestions(r.data)).catch(() => setQuestions([]))
  useEffect(() => { load() }, [group]) // eslint-disable-line react-hooks/exhaustive-deps

  const remove = async (q: MentorQuestionItem) => {
    if (!(await confirm({ title: 'Delete your question?', message: 'Its answers are deleted with it.', confirmLabel: 'Delete', tone: 'danger' }))) return
    try {
      await api.delete(`/portal/mentoring/questions/${q.id}`)
      load()
    } catch (err) {
      toast.error(apiError(err, 'Could not delete.'))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <button onClick={() => setGroup('')} className={cn('px-3 py-1.5 rounded-full text-sm border', !group ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>All</button>
        {groups.map((g) => (
          <button key={g.group} onClick={() => setGroup(g.group)}
            className={cn('px-3 py-1.5 rounded-full text-sm border', group === g.group ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
            {g.group}{g.questions > 0 && <span className="opacity-70"> · {g.questions}</span>}{g.yours && ' ★'}
          </button>
        ))}
      </div>
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-gray-500">{group ? `${groups.find((g) => g.group === group)?.mentors ?? 0} mentor(s) answer in this group.` : 'Questions from every group.'}</p>
        <button onClick={() => setAsking(true)} className={primaryBtn}><MessagesSquare className="w-4 h-4" />Ask a question</button>
      </div>
      {!questions ? <p className="text-center py-6 text-gray-400">Loading...</p> : questions.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-sm text-gray-400">No questions here yet. Be the first to ask.</div>
      ) : (
        <div className="space-y-3">{questions.map((q) => <QuestionThread key={q.id} q={q} onDelete={q.mine ? () => remove(q) : undefined} />)}</div>
      )}
      {asking && <AskModal groups={groups.map((g) => g.group)} initial={group || groups.find((g) => g.yours)?.group || 'General'}
        onClose={() => setAsking(false)} onAsked={(g) => { setAsking(false); setGroup(g); load() }} />}
    </div>
  )
}

function AskModal({ groups, initial, onClose, onAsked }: { groups: string[]; initial: string; onClose: () => void; onAsked: (group: string) => void }) {
  const toast = useToast()
  const [group, setGroup] = useState(initial)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [anonymous, setAnonymous] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (title.trim().length < 10) { setError('Write your question as a full sentence.'); return }
    setBusy(true)
    setError('')
    try {
      await api.post('/portal/mentoring/questions', { group, title, body, anonymous })
      toast.success('Question posted')
      onAsked(group)
    } catch (err) {
      setError(apiError(err, 'Could not post your question.'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal onClose={onClose} isDirty={!!(title.trim() || body.trim())} panelClassName="w-full max-w-lg">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>Ask the mentors</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={submit} className="p-6 space-y-4">
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Group</span>
          <select value={group} onChange={(e) => setGroup(e.target.value)} className={inputClass}>{groups.map((g) => <option key={g}>{g}</option>)}</select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Question *</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className={inputClass} placeholder="e.g. Which projects impress interviewers for data analyst roles?" />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Details</span>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={4} maxLength={2000} className={inputClass} />
        </label>
        <label className="flex items-start gap-2 text-sm text-gray-700">
          <input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} className="mt-0.5 rounded" />
          <span>Ask anonymously<span className="block text-[11px] text-gray-400">Hidden from other students and mentors. Your placement cell can still see who asked.</span></span>
        </label>
        {error && <ErrorNote text={error} />}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Posting...' : 'Post question'}</button>
        </div>
      </form>
    </Modal>
  )
}

// --- volunteer ----------------------------------------------------------------------

function Volunteer({ state, onDone }: { state: { eligible: boolean; status: string | null; groups: string[] }; onDone: (s: { eligible: boolean; status: string | null; groups: string[] }) => void }) {
  const toast = useToast()
  const [groups, setGroups] = useState<string[]>([])
  const [expertise, setExpertise] = useState('')
  const [bio, setBio] = useState('')
  const [availability, setAvailability] = useState('')
  const [linkedin, setLinkedin] = useState('')
  const [busy, setBusy] = useState(false)

  if (state.status) {
    const msg: Record<string, string> = {
      pending: 'Thanks for volunteering! Your placement cell will review it and let you in.',
      active: 'You are a peer mentor. Open your mentor inbox to see requests and questions.',
      paused: 'Your mentor profile is paused. Reactivate it from your mentor inbox.',
      declined: 'Your placement cell did not take up your offer this time.',
    }
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-3">
        <p className="text-sm text-gray-700">{msg[state.status] ?? state.status}</p>
        {(state.status === 'active' || state.status === 'paused') && <Link to="/mentor" className={primaryBtn}>Open mentor inbox</Link>}
      </div>
    )
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      const { data } = await api.post('/portal/mentoring/volunteer', {
        groups, expertise, bio, availability, linkedin_url: linkedin || null,
      })
      toast.success('Thanks! Your placement cell will review it.')
      onDone(data)
    } catch (err) {
      toast.error(apiError(err, 'Could not submit.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
      <div>
        <h2 className="font-semibold text-gray-900 flex items-center gap-2"><HandHeart className="w-5 h-5 text-primary-600" />Help the juniors who come after you</h2>
        <p className="text-sm text-gray-500">You've been placed, so you know exactly what it took. Offer a couple of 15-minute chats a week and answer questions in the groups.</p>
      </div>
      <fieldset>
        <legend className="text-xs font-medium text-gray-500 mb-1">Groups you can help in</legend>
        <div className="flex flex-wrap gap-2">
          {state.groups.map((g) => (
            <label key={g} className={cn('px-3 py-1.5 rounded-full text-sm border cursor-pointer', groups.includes(g) ? 'bg-primary-50 border-primary-300 text-primary-700' : 'border-gray-200 text-gray-600')}>
              <input type="checkbox" className="sr-only" checked={groups.includes(g)}
                onChange={(e) => setGroups(e.target.checked ? [...groups, g].slice(0, 6) : groups.filter((x) => x !== g))} />
              {g}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">What can you help with?</span>
        <input value={expertise} onChange={(e) => setExpertise(e.target.value)} maxLength={500} className={inputClass} placeholder="e.g. TCS NQT prep, Java interviews, resume review" /></label>
      <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">A line about you</span>
        <textarea value={bio} onChange={(e) => setBio(e.target.value)} rows={3} maxLength={1500} className={inputClass} /></label>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">When are you usually free?</span>
          <input value={availability} onChange={(e) => setAvailability(e.target.value)} maxLength={200} className={inputClass} placeholder="e.g. Sunday evenings" /></label>
        <label className="block"><span className="block text-xs font-medium text-gray-500 mb-1">LinkedIn (optional)</span>
          <input value={linkedin} onChange={(e) => setLinkedin(e.target.value)} maxLength={300} className={inputClass} placeholder="https://linkedin.com/in/..." /></label>
      </div>
      <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Sending...' : 'Volunteer as a peer mentor'}</button>
    </form>
  )
}
