import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BookOpen, Check, ExternalLink, Search, Sparkles } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { inputClass } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * The learning library: free courses, docs, practice sites and books, with
 * picks for the skills the student's target roles still need.
 */

type State = 'saved' | 'started' | 'done' | null
export interface Resource {
  id: number; slug: string; title: string; provider: string | null; url: string; kind: string; level: string
  about: string | null; skills: string[]; hours: number | null; cost: string; state: State
}
interface Library {
  recommended: { skill: string; role: string; resources: Resource[] }[]
  has_targets: boolean
  items: Resource[]
  total: number
  skills: { name: string; count: number }[]
  mine: Record<'saved' | 'started' | 'done', number>
}

export const KIND_LABEL: Record<string, string> = { course: 'Course', docs: 'Guide', practice: 'Practice', book: 'Book', video: 'Video' }
const LEVEL_LABEL: Record<string, string> = { beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced', any: '' }
const STATE_LABEL: Record<'saved' | 'started' | 'done', string> = { saved: 'Saved', started: 'Doing it', done: 'Finished' }

export default function Learning() {
  const toast = useToast()
  const [lib, setLib] = useState<Library | null>(null)
  const [error, setError] = useState('')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [skill, setSkill] = useState('')
  const [kind, setKind] = useState('')
  const [mineOnly, setMineOnly] = useState(false)

  useEffect(() => {
    api.get<Library>('/portal/learning', { params: { ...(query ? { q: query } : {}), ...(skill ? { skill } : {}), ...(kind ? { kind } : {}) } })
      .then((r) => { setLib(r.data); setError('') })
      .catch((e) => setError(apiError(e, 'Could not load the library.')))
  }, [query, skill, kind])

  const setState = async (r: Resource, state: State) => {
    try {
      await api.put(`/portal/learning/${r.id}/state`, { state })
      const patch = (x: Resource) => (x.id === r.id ? { ...x, state } : x)
      setLib((l) => {
        if (!l) return l
        const items = l.items.map(patch)
        const before = l.items.find((x) => x.id === r.id)?.state ?? r.state
        const mine = { ...l.mine }
        if (before) mine[before] -= 1
        if (state) mine[state] += 1
        return { ...l, items, mine, recommended: l.recommended.map((g) => ({ ...g, resources: g.resources.map(patch) })) }
      })
    } catch (e) {
      toast.error(apiError(e, 'Could not save that.'))
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!lib) return <p className="text-sm text-gray-400">Loading…</p>
  const tracked = lib.mine.saved + lib.mine.started + lib.mine.done
  const items = mineOnly ? lib.items.filter((r) => r.state) : lib.items

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Learn</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Free courses, guides, practice sites and books, most from the people who make the technology. Mark what you’re working on to keep track.
        </p>
      </div>

      {lib.recommended.length > 0 ? (
        <section className="bg-white rounded-xl border border-primary-200 p-4 space-y-3" aria-label="Picked for you">
          <h2 className="font-semibold text-gray-900 flex items-center gap-2"><Sparkles className="w-4 h-4 text-primary-600" aria-hidden="true" />Picked for the skills you’re missing</h2>
          {lib.recommended.map((g) => (
            <div key={g.skill}>
              <p className="text-sm text-gray-700"><span className="font-medium">{g.skill}</span> <span className="text-gray-500">for {g.role}</span></p>
              <ul className="mt-1.5 grid gap-2 sm:grid-cols-2">
                {g.resources.map((r) => <ResourceCard key={r.id} r={r} onState={setState} compact />)}
              </ul>
            </div>
          ))}
        </section>
      ) : !lib.has_targets && (
        <p className="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700">
          Set a target role on the <Link to="/portal/career" className="text-primary-700 underline">Career page</Link> and we’ll pick resources for the skills it needs.
        </p>
      )}

      <div className="flex flex-wrap gap-2 items-center">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()) }}>
          <input aria-label="Search the library" value={q} onChange={(e) => setQ(e.target.value)} className={`${inputClass} w-56`} placeholder="Search, e.g. SQL" />
          <button type="submit" className="px-3 rounded-lg border border-gray-200 hover:bg-gray-50" aria-label="Search"><Search className="w-4 h-4" aria-hidden="true" /></button>
        </form>
        <select aria-label="Skill" value={skill} onChange={(e) => setSkill(e.target.value)} className={`${inputClass} max-w-[12rem]`}>
          <option value="">Every skill</option>
          {lib.skills.map((s) => <option key={s.name} value={s.name}>{s.name} ({s.count})</option>)}
        </select>
        <select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)} className={`${inputClass} max-w-[10rem]`}>
          <option value="">Every kind</option>
          {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        {tracked > 0 && (
          <label className="text-sm text-gray-700 inline-flex items-center gap-1.5">
            <input type="checkbox" checked={mineOnly} onChange={(e) => setMineOnly(e.target.checked)} />
            Only mine ({lib.mine.started} doing, {lib.mine.done} finished, {lib.mine.saved} saved)
          </label>
        )}
      </div>

      {items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <BookOpen className="w-8 h-8 text-gray-300 mx-auto mb-2" aria-hidden="true" />
          <p className="text-sm text-gray-600">Nothing matches. Try another word or skill.</p>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {items.map((r) => <ResourceCard key={r.id} r={r} onState={setState} />)}
        </ul>
      )}
    </div>
  )
}

function ResourceCard({ r, onState, compact }: { r: Resource; onState: (r: Resource, s: State) => void; compact?: boolean }) {
  const meta = [KIND_LABEL[r.kind] ?? r.kind, LEVEL_LABEL[r.level], r.hours ? `about ${r.hours} h` : '',
    r.cost === 'free_certificate_paid' ? 'free, certificate costs extra' : 'free'].filter(Boolean).join(' · ')
  return (
    <li className={cn('rounded-xl border bg-white p-3 flex flex-col gap-1.5', r.state === 'done' ? 'border-green-200' : 'border-gray-200')}>
      <a href={r.url} target="_blank" rel="noopener noreferrer" className="font-medium text-gray-900 hover:text-primary-700 inline-flex items-start gap-1">
        {r.title}<ExternalLink className="w-3.5 h-3.5 mt-1 shrink-0 text-gray-400" aria-hidden="true" />
      </a>
      <p className="text-xs text-gray-500">{[r.provider, meta].filter(Boolean).join(' · ')}</p>
      {!compact && r.about && <p className="text-sm text-gray-700">{r.about}</p>}
      {!compact && r.skills.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {r.skills.map((s) => <span key={s} className="px-1.5 py-0.5 rounded bg-gray-100 text-[11px] text-gray-600">{s}</span>)}
        </div>
      )}
      <div className="flex flex-wrap gap-1 mt-auto pt-1" role="group" aria-label={`Your progress on ${r.title}`}>
        {(['saved', 'started', 'done'] as const).map((s) => (
          <button key={s} type="button" aria-pressed={r.state === s} onClick={() => onState(r, r.state === s ? null : s)}
            className={cn('px-2 py-0.5 rounded-full text-xs border inline-flex items-center gap-1',
              r.state === s ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
            {r.state === s && <Check className="w-3 h-3" aria-hidden="true" />}{STATE_LABEL[s]}
          </button>
        ))}
      </div>
    </li>
  )
}
