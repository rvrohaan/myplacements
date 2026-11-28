import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bookmark, CalendarClock, CheckCircle2, ExternalLink, Flag, MapPin, Search, Trophy, Users } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from './coach-ui'

/**
 * Hackathons, coding contests, case competitions and more, open to college
 * students now, matched to the student's discipline and skills. Every one
 * links to its official registration page.
 */

type Mark = 'saved' | 'registered' | 'done'
type Scope = 'for_you' | 'all' | 'mine'

interface Competition {
  id: number
  title: string
  organiser: string | null
  kind: string
  mode: 'online' | 'offline' | 'hybrid' | null
  location: string | null
  eligibility: string | null
  disciplines: string[]
  skills: string[]
  summary: string | null
  prizes: string | null
  team_size: string | null
  fee: string | null
  registration_url: string
  registration_deadline: string | null
  starts_on: string | null
  ends_on: string | null
  fits_discipline: boolean
  your_skills: string[]
  days_left: number | null
  mark: Mark | null
}

interface Listing {
  items: Competition[]
  disciplines: string[]
  counts: Record<Mark, number>
}

export const KIND_LABEL: Record<string, string> = {
  hackathon: 'Hackathon',
  coding_contest: 'Coding contest',
  case_competition: 'Case competition',
  ideathon: 'Ideathon',
  quiz: 'Quiz',
  design: 'Design challenge',
  olympiad: 'Olympiad',
  research: 'Research / paper',
  other: 'Other',
}
const MARKS: { key: Mark; label: string }[] = [
  { key: 'saved', label: 'Save' },
  { key: 'registered', label: 'I’ve registered' },
  { key: 'done', label: 'I took part' },
]

export default function Competitions() {
  const toast = useToast()
  const [scope, setScope] = useState<Scope>('for_you')
  const [kind, setKind] = useState('')
  const [mode, setMode] = useState('')
  const [typed, setTyped] = useState('')
  const [q, setQ] = useState('')
  const [data, setData] = useState<Listing | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setData(null)
    setError('')
    api.get<Listing>('/portal/competitions', { params: { scope, kind: kind || undefined, mode: mode || undefined, q: q || undefined } })
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load competitions.')))
  }, [scope, kind, mode, q])

  const setMark = async (c: Competition, next: Mark | null) => {
    try {
      await api.put(`/portal/competitions/${c.id}/mark`, { status: next })
      setData((d) => {
        if (!d) return d
        const counts = { ...d.counts }
        if (c.mark) counts[c.mark] -= 1
        if (next) counts[next] += 1
        const items = d.items.map((x) => (x.id === c.id ? { ...x, mark: next } : x))
        return { ...d, counts, items: scope === 'mine' ? items.filter((x) => x.mark) : items }
      })
    } catch (e) {
      toast.error(apiError(e, 'Could not save that.'))
    }
  }

  const mine = data ? data.counts.saved + data.counts.registered + data.counts.done : 0

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Competitions</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Hackathons, coding contests, case competitions and more that are open now. Register on the official page;
          when you’ve taken part, add it to your Achievements so it’s on your resume.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Which competitions" className="inline-flex rounded-lg border border-gray-200 bg-white p-0.5">
          {([['for_you', 'For you'], ['all', 'All open'], ['mine', `My list${mine ? ` (${mine})` : ''}`]] as [Scope, string][]).map(([key, label]) => (
            <button key={key} role="tab" aria-selected={scope === key} onClick={() => setScope(key)}
              className={cn('px-3 py-1.5 text-sm rounded-md', scope === key ? 'bg-primary-600 text-white' : 'text-gray-600 hover:bg-gray-50')}>
              {label}
            </button>
          ))}
        </div>
        <select aria-label="Type" value={kind} onChange={(e) => setKind(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
          <option value="">Every type</option>
          {Object.entries(KIND_LABEL).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
        <select aria-label="Mode" value={mode} onChange={(e) => setMode(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
          <option value="">Online or in person</option>
          <option value="online">Online</option>
          <option value="offline">In person</option>
          <option value="hybrid">Hybrid</option>
        </select>
        <form onSubmit={(e) => { e.preventDefault(); setQ(typed.trim()) }} className="relative flex-1 min-w-[180px] max-w-xs">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Search competitions" maxLength={80}
            placeholder="Name, organiser or skill" className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500" />
        </form>
      </div>

      {scope === 'for_you' && data && data.disciplines.length === 0 && (
        <p className="text-xs text-gray-500">We couldn’t tell your discipline from your profile, so this shows everything open.</p>
      )}

      {error && <ErrorNote text={error} />}
      {!data && !error && <p className="text-sm text-gray-400">Loading…</p>}
      {data && data.items.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <Trophy className="w-8 h-8 text-gray-300 mx-auto mb-2" aria-hidden="true" />
          <p className="text-sm text-gray-600">
            {scope === 'mine' ? 'Nothing saved yet. Save a competition to keep track of it here.'
              : q || kind || mode ? 'Nothing matches. Try a broader search.'
                : scope === 'for_you' ? <>Nothing open for your discipline right now. <button className="text-primary-600 hover:underline" onClick={() => setScope('all')}>See all open competitions</button>.</>
                  : 'No competitions are open right now. New ones are added every week.'}
          </p>
        </div>
      )}

      <ul className="space-y-3">
        {data?.items.map((c) => (
          <li key={c.id} className="bg-white rounded-xl border border-gray-200 p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-xs text-gray-500">{c.organiser ?? ' '}</p>
                <h2 className="font-semibold text-gray-900">{c.title}</h2>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                <span className="px-1.5 py-0.5 rounded border border-violet-200 bg-violet-50 text-[11px] font-medium text-violet-700">{KIND_LABEL[c.kind] ?? c.kind}</span>
                <Deadline c={c} />
              </div>
            </div>
            <p className="text-xs text-gray-500 mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
              {c.mode && <span className="inline-flex items-center gap-1"><MapPin className="w-3 h-3" aria-hidden="true" />{c.mode === 'online' ? 'Online' : c.location || (c.mode === 'hybrid' ? 'Hybrid' : 'In person')}</span>}
              {c.team_size && <span className="inline-flex items-center gap-1"><Users className="w-3 h-3" aria-hidden="true" />Team {c.team_size}</span>}
              {c.fee && <span>{/^free$/i.test(c.fee) ? 'Free to enter' : `Fee: ${c.fee}`}</span>}
              {c.starts_on && <span>Runs {formatDate(c.starts_on)}{c.ends_on && c.ends_on !== c.starts_on ? ` – ${formatDate(c.ends_on)}` : ''}</span>}
            </p>
            {c.summary && <p className="text-sm text-gray-700 mt-2">{c.summary}</p>}
            {c.eligibility && <p className="text-xs text-gray-600 mt-1"><span className="font-medium">Who can enter:</span> {c.eligibility}</p>}
            {c.prizes && <p className="text-xs text-gray-600 mt-0.5"><span className="font-medium">Prizes:</span> {c.prizes}</p>}
            {c.skills.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-2">
                {c.skills.map((s) => {
                  const have = c.your_skills.includes(s)
                  return (
                    <span key={s} className={cn('px-1.5 py-0.5 rounded text-[11px]', have ? 'bg-green-50 text-green-800 border border-green-200' : 'bg-gray-100 text-gray-700')}>
                      {have && <CheckCircle2 className="inline w-3 h-3 mr-0.5 -mt-0.5" aria-label="You have this skill" />}{s}
                    </span>
                  )
                })}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 mt-3">
              <a href={c.registration_url} target="_blank" rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
                <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />Official page
              </a>
              <div role="group" aria-label={`Your mark for ${c.title}`} className="inline-flex flex-wrap gap-1">
                {MARKS.map((m) => {
                  const on = c.mark === m.key
                  return (
                    <button key={m.key} type="button" aria-pressed={on} onClick={() => setMark(c, on ? null : m.key)}
                      className={cn('inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-sm border',
                        on ? 'border-green-300 bg-green-50 text-green-800' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
                      {m.key === 'saved' ? <Bookmark className="w-3.5 h-3.5" aria-hidden="true" /> : m.key === 'registered' ? <Flag className="w-3.5 h-3.5" aria-hidden="true" /> : <Trophy className="w-3.5 h-3.5" aria-hidden="true" />}
                      {m.label}
                    </button>
                  )
                })}
              </div>
              {c.mark === 'done' && (
                <Link to={`/portal/achievements?${new URLSearchParams({ add: 'competition', title: c.title, organisation: c.organiser ?? '', url: c.registration_url })}`}
                  className="text-sm text-primary-600 hover:underline">Add it to Achievements</Link>
              )}
            </div>
          </li>
        ))}
      </ul>

      <p className="text-xs text-gray-400">
        Found on organisers’ official pages and registration platforms. Check the rules on the official page before you register;
        never pay anyone who contacts you to secure a place.
      </p>
    </div>
  )
}

function Deadline({ c }: { c: Competition }) {
  if (c.days_left == null) {
    return c.registration_deadline ? null : <span className="text-[11px] text-gray-500">Deadline not stated</span>
  }
  const urgent = c.days_left <= 3
  const text = c.days_left < 0 ? 'Registration closed' : c.days_left === 0 ? 'Closes today' : c.days_left === 1 ? 'Closes tomorrow' : `Closes in ${c.days_left} days`
  return (
    <span className={cn('inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[11px] font-medium',
      c.days_left < 0 ? 'border-gray-200 bg-gray-50 text-gray-500' : urgent ? 'border-red-200 bg-red-50 text-red-700' : 'border-gray-200 bg-white text-gray-600')}
      title={c.registration_deadline ? `Register by ${formatDate(c.registration_deadline)}` : undefined}>
      <CalendarClock className="w-3 h-3" aria-hidden="true" />{text}
    </span>
  )
}
