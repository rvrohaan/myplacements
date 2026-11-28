import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, FlaskConical, Gem, Lightbulb, Plus, Sparkles, Trash2, Wrench } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * AI project ideas, Premium and Gold: industry projects that build what the
 * student's target roles ask for, and research or deep-tech questions to
 * investigate. Free students see what it is and how to get it.
 */

type Kind = 'industry' | 'research'
type Status = 'idea' | 'saved' | 'started' | 'done'
interface Idea {
  id: number; kind: Kind; title: string; summary: string | null; skills_used: string[]; skills_new: string[]
  difficulty: string | null; weeks: number | null; focus: string | null; status: Status; created_at: string
  details: {
    problem?: string | null; why_it_matters?: string | null; steps?: string[]; deliverables?: string | null; related_to?: string | null
    research_question?: string | null; approach?: string | null; tools?: string[]; search_terms?: string[]; outcome?: string | null
  }
}
interface Data {
  ideas: Idea[]
  access: { plan: 'free' | 'premium' | 'gold' } & Record<Kind, { limit: number; used: number }>
  ai_available: boolean
  site_url: string | null
}

const KIND: Record<Kind, { label: string; icon: typeof Wrench; about: string; placeholder: string }> = {
  industry: {
    label: 'Industry projects', icon: Wrench,
    about: 'Projects a recruiter for your target roles would recognise as real work, using the skills you have and building the ones those roles still need.',
    placeholder: 'Optional: a focus, e.g. fintech, healthcare, a specific company',
  },
  research: {
    label: 'Research & deep-tech ideas', icon: FlaskConical,
    about: 'Open questions you could investigate over a semester or two: for a final-year project, a paper or a postgraduate application.',
    placeholder: 'Optional: an area, e.g. battery materials, edge AI, water quality',
  },
}
const STATUS: Record<Status, string> = { idea: 'New', saved: 'Saved', started: 'Working on it', done: 'Done' }

export default function ProjectIdeas() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [kind, setKind] = useState<Kind>('industry')
  const [focus, setFocus] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<Data>('/portal/projects').then((r) => setData(r.data)).catch((e) => setError(apiError(e, 'Could not load your ideas.')))
  }, [])

  if (error) return <ErrorNote text={error} />
  if (!data) return <p className="text-sm text-gray-400">Loading…</p>

  const access = data.access[kind]
  const locked = access.limit === 0
  const left = Math.max(0, access.limit - access.used)
  const ideas = data.ideas.filter((i) => i.kind === kind)

  const generate = async () => {
    setBusy(true)
    try {
      const r = await api.post<Data>('/portal/projects/generate', { kind, focus: focus.trim() || null })
      setData(r.data)
      setFocus('')
      toast.success('Three new ideas')
    } catch (e) {
      toast.error(apiError(e, 'Could not get ideas right now.'))
    } finally {
      setBusy(false)
    }
  }
  const setStatus = async (idea: Idea, status: Status) => {
    try {
      const r = await api.put<Idea>(`/portal/projects/${idea.id}`, { status })
      setData({ ...data, ideas: data.ideas.map((i) => (i.id === idea.id ? r.data : i)) })
    } catch (e) {
      toast.error(apiError(e, 'Could not save that.'))
    }
  }
  const remove = async (idea: Idea) => {
    if (!(await confirm({ title: `Remove “${idea.title}”?`, message: 'It comes off your list.', confirmLabel: 'Remove', tone: 'danger' }))) return
    try {
      await api.delete(`/portal/projects/${idea.id}`)
      setData({ ...data, ideas: data.ideas.filter((i) => i.id !== idea.id) })
    } catch (e) {
      toast.error(apiError(e, 'Could not remove it.'))
    }
  }

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Project Ideas</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">Ideas picked for you by AI from your skills, your target roles and what your target employers are building.</p>
      </div>

      {data.site_url && (
        <a href={data.site_url} target="_blank" rel="noopener noreferrer"
          className="flex items-center gap-2 rounded-lg border border-primary-200 bg-primary-50 px-4 py-2 text-sm text-primary-900 hover:bg-primary-100">
          <Lightbulb className="w-4 h-4" aria-hidden="true" />More projects, guides and showcases on our projects site<ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
        </a>
      )}

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Kind of idea">
        {(Object.keys(KIND) as Kind[]).map((k) => {
          const Icon = KIND[k].icon
          return (
            <button key={k} role="tab" aria-selected={kind === k} onClick={() => setKind(k)}
              className={cn('px-3 py-1.5 rounded-full text-sm border inline-flex items-center gap-1.5', kind === k
                ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
              <Icon className="w-4 h-4" aria-hidden="true" />{KIND[k].label}
            </button>
          )
        })}
      </div>

      <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <p className="text-sm text-gray-700">{KIND[kind].about}</p>
        {locked ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 space-y-2">
            <p className="flex items-center gap-1.5 font-medium"><Gem className="w-4 h-4" aria-hidden="true" />Part of Premium and Gold</p>
            <p>Premium gives you {kind === 'industry' ? '5' : '3'} sets of ideas a month and Gold {kind === 'industry' ? '20' : '10'}, three ideas in each.</p>
            <Link to="/portal/subscription" className={primaryBtn}>See plans</Link>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap gap-2">
              <input aria-label="Focus" value={focus} maxLength={300} onChange={(e) => setFocus(e.target.value)}
                className={cn(inputClass, 'flex-1 min-w-[14rem]')} placeholder={KIND[kind].placeholder} />
              <button onClick={generate} disabled={busy || left === 0 || !data.ai_available} className={primaryBtn}>
                <Sparkles className="w-4 h-4" aria-hidden="true" />{busy ? 'Thinking… (up to a minute)' : 'Suggest 3 ideas'}
              </button>
            </div>
            <p className="text-xs text-gray-500">
              {left} of {access.limit} left this month on your {data.access.plan === 'gold' ? 'Gold' : 'Premium'} plan.
              {!data.ai_available && ' The AI coach isn’t set up yet.'}
            </p>
          </>
        )}
      </section>

      {ideas.length === 0 ? (
        !locked && <p className="text-sm text-gray-500">No ideas yet. Ask for some above.</p>
      ) : (
        <ul className="space-y-3">
          {ideas.map((i) => <IdeaCard key={i.id} idea={i} onStatus={setStatus} onRemove={remove} />)}
        </ul>
      )}
    </div>
  )
}

function IdeaCard({ idea, onStatus, onRemove }: { idea: Idea; onStatus: (i: Idea, s: Status) => void; onRemove: (i: Idea) => void }) {
  const d = idea.details
  const addLink = `/portal/achievements?add=project&title=${encodeURIComponent(idea.title)}`
  return (
    <li className={cn('bg-white rounded-xl border p-4 space-y-2', idea.status === 'done' ? 'border-green-200' : 'border-gray-200')}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold text-gray-900">{idea.title}</h2>
          <p className="text-xs text-gray-500">
            {[idea.difficulty && idea.difficulty[0].toUpperCase() + idea.difficulty.slice(1), idea.weeks && `about ${idea.weeks} weeks part-time`,
              idea.focus && `focus: ${idea.focus}`, `suggested ${formatDate(idea.created_at)}`].filter(Boolean).join(' · ')}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <select aria-label={`Status of ${idea.title}`} value={idea.status} onChange={(e) => onStatus(idea, e.target.value as Status)}
            className="text-xs border border-gray-200 rounded-lg px-2 py-1 bg-white">
            {(Object.keys(STATUS) as Status[]).map((s) => <option key={s} value={s}>{STATUS[s]}</option>)}
          </select>
          <button className="p-1.5 rounded hover:bg-red-50" onClick={() => onRemove(idea)} aria-label={`Remove ${idea.title}`}>
            <Trash2 className="w-4 h-4 text-red-600" aria-hidden="true" />
          </button>
        </div>
      </div>
      {idea.summary && <p className="text-sm text-gray-700">{idea.summary}</p>}
      <dl className="text-sm space-y-1.5">
        {d.research_question && <Row label="Question">{d.research_question}</Row>}
        {d.problem && <Row label="The problem">{d.problem}</Row>}
        {d.why_it_matters && <Row label="Why employers care">{d.why_it_matters}</Row>}
        {d.related_to && <Row label="Builds on">{d.related_to}</Row>}
        {d.approach && <Row label="Approach">{d.approach}</Row>}
        {d.steps && d.steps.length > 0 && (
          <Row label="Steps"><ol className="list-decimal ml-4 space-y-0.5">{d.steps.map((s, n) => <li key={n}>{s}</li>)}</ol></Row>
        )}
        {d.tools && d.tools.length > 0 && <Row label="Tools">{d.tools.join(', ')}</Row>}
        {d.deliverables && <Row label="To show">{d.deliverables}</Row>}
        {d.outcome && <Row label="A good outcome">{d.outcome}</Row>}
        {d.search_terms && d.search_terms.length > 0 && (
          <Row label="Find the literature">
            <span className="flex flex-wrap gap-1.5">
              {d.search_terms.map((t) => (
                <a key={t} href={`https://scholar.google.com/scholar?q=${encodeURIComponent(t)}`} target="_blank" rel="noopener noreferrer"
                  className="px-2 py-0.5 rounded-full bg-gray-100 text-xs text-gray-700 hover:bg-gray-200">{t}</a>
              ))}
            </span>
          </Row>
        )}
      </dl>
      {(idea.skills_used.length > 0 || idea.skills_new.length > 0) && (
        <div className="flex flex-wrap gap-1.5 text-xs">
          {idea.skills_used.map((s) => <span key={`u-${s}`} className="px-2 py-0.5 rounded-full bg-green-50 text-green-800 border border-green-200">Uses {s}</span>)}
          {idea.skills_new.map((s) => <span key={`n-${s}`} className="px-2 py-0.5 rounded-full bg-primary-50 text-primary-700">Learns {s}</span>)}
        </div>
      )}
      {idea.status === 'done' && (
        <Link to={addLink} className={cn(ghostBtn, 'text-xs')}><Plus className="w-3.5 h-3.5" aria-hidden="true" />Add it to your achievements</Link>
      )}
    </li>
  )
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid sm:grid-cols-[9rem_1fr] gap-x-3">
      <dt className="text-gray-500">{label}</dt>
      <dd className="text-gray-800">{children}</dd>
    </div>
  )
}
