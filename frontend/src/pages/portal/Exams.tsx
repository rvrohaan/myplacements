import { useEffect, useState } from 'react'
import { BookOpenCheck, CalendarClock, ExternalLink, Info, Star } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from './coach-ui'

/**
 * Competitive exams - GATE, CAT, GRE, UPSC and the rest: what each leads to,
 * who it suits, its format, when it is usually held, the official site and
 * free official resources. Exams for the student's own discipline come first.
 */

interface Resource { label: string; url: string; note?: string }
interface Cycle { label: string | null; dates: string | null; registration: string | null; url: string | null; checked_on: string | null }

export interface Exam {
  id: number
  slug: string
  name: string
  full_name: string | null
  conducting_body: string | null
  category: string
  leads_to: string | null
  who_for: string | null
  disciplines: string[]
  pattern: string | null
  usual_timing: string | null
  official_url: string | null
  resources: Resource[]
  cycle: Cycle | null
  check_note: string
  relevant: boolean
  specific: boolean
  following: boolean
}

export const CATEGORY_LABEL: Record<string, string> = {
  postgraduate: 'Higher studies in India',
  study_abroad: 'Study abroad',
  government: 'Government jobs',
  banking: 'Banking',
  law: 'Law',
  professional: 'Professional qualifications',
  research: 'Research and teaching',
}

export default function Exams() {
  const toast = useToast()
  const [items, setItems] = useState<Exam[] | null>(null)
  const [disciplines, setDisciplines] = useState<string[]>([])
  const [showAll, setShowAll] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<{ items: Exam[]; disciplines: string[] }>('/portal/exams')
      .then((r) => { setItems(r.data.items); setDisciplines(r.data.disciplines) })
      .catch((e) => setError(apiError(e, 'Could not load the exams.')))
  }, [])

  const follow = async (e: Exam) => {
    try {
      await api.put(`/portal/exams/${e.id}/follow`, { following: !e.following })
      setItems((list) => list?.map((x) => (x.id === e.id ? { ...x, following: !e.following } : x)) ?? list)
    } catch (err) {
      toast.error(apiError(err, 'Could not save that.'))
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!items) return <p className="text-sm text-gray-400">Loading…</p>

  const following = items.filter((e) => e.following)
  const rest = items.filter((e) => !e.following && (showAll || e.relevant))
  const hidden = items.filter((e) => !e.following && !e.relevant).length
  const groups = Object.keys(CATEGORY_LABEL)
    .map((cat) => ({ cat, list: rest.filter((e) => e.category === cat) }))
    .filter((g) => g.list.length)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Competitive exams</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          GATE, CAT, GRE, UPSC and more: what each leads to, who it suits, how it works, and the official site and free
          resources to prepare with. {disciplines.length > 0 && 'Exams for your discipline are listed first.'}
        </p>
      </div>

      {following.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold text-gray-900">Preparing for</h2>
          {following.map((e) => <ExamCard key={e.id} exam={e} onFollow={() => follow(e)} />)}
        </section>
      )}

      {groups.map((g) => (
        <section key={g.cat} className="space-y-3">
          <h2 className="font-semibold text-gray-900">{CATEGORY_LABEL[g.cat]}</h2>
          {g.list.map((e) => <ExamCard key={e.id} exam={e} onFollow={() => follow(e)} />)}
        </section>
      ))}

      {hidden > 0 && (
        <button onClick={() => setShowAll((s) => !s)} className="text-sm text-primary-600 hover:underline">
          {showAll ? 'Show only exams for my discipline' : `Show ${hidden} more ${hidden === 1 ? 'exam' : 'exams'} for other disciplines`}
        </button>
      )}

      <p className="text-xs text-gray-400 flex gap-1.5">
        <Info className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
        Dates, fees and eligibility change every year. Always confirm on the official site, and register only there.
      </p>
    </div>
  )
}

export function ExamCard({ exam: e, onFollow }: { exam: Exam; onFollow?: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <article className="bg-white rounded-xl border border-gray-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold text-gray-900">{e.name}
            {e.full_name && <span className="ml-1.5 text-sm font-normal text-gray-500">{e.full_name}</span>}
          </h3>
          {e.conducting_body && <p className="text-xs text-gray-500">{e.conducting_body}</p>}
        </div>
        {onFollow && (
          <button type="button" aria-pressed={e.following} onClick={onFollow}
            className={cn('inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-sm border',
              e.following ? 'border-amber-300 bg-amber-50 text-amber-800' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
            <Star className={cn('w-3.5 h-3.5', e.following && 'fill-amber-400 text-amber-500')} aria-hidden="true" />
            {e.following ? 'Preparing' : 'I’m preparing for this'}
          </button>
        )}
      </div>

      {e.leads_to && <p className="text-sm text-gray-700 mt-2"><span className="font-medium">Leads to:</span> {e.leads_to}</p>}
      {e.who_for && <p className="text-sm text-gray-700 mt-1"><span className="font-medium">Who it suits:</span> {e.who_for}</p>}
      {e.usual_timing && (
        <p className="text-sm text-gray-700 mt-1 inline-flex items-start gap-1.5">
          <CalendarClock className="w-4 h-4 mt-0.5 text-gray-500 shrink-0" aria-hidden="true" />{e.usual_timing}
        </p>
      )}

      {e.cycle && (
        <div className="mt-2 rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-950">
          <p className="font-medium">{e.cycle.label ?? 'This cycle'}</p>
          {e.cycle.dates && <p>Exam: {e.cycle.dates}</p>}
          {e.cycle.registration && <p>Registration: {e.cycle.registration}</p>}
          {e.cycle.url && (
            <p className="text-xs text-blue-800 mt-1">
              From the <a href={e.cycle.url} target="_blank" rel="noopener noreferrer" className="underline">official notice</a>
              {e.cycle.checked_on && <>, checked {formatDate(e.cycle.checked_on)}</>}.
            </p>
          )}
        </div>
      )}

      {e.pattern && (
        <div className="mt-2">
          <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="text-xs text-primary-600 hover:underline">
            {open ? 'Hide the format' : 'How the exam works'}
          </button>
          {open && <p className="text-sm text-gray-700 mt-1">{e.pattern}</p>}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 mt-3">
        {e.official_url ? (
          <a href={e.official_url} target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
            <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />Official site
          </a>
        ) : (
          <span className="text-xs text-gray-500">The official site for this year’s exam is linked here once it is published.</span>
        )}
      </div>

      {e.resources.length > 0 && (
        <div className="mt-3 border-t border-gray-100 pt-2">
          <p className="text-xs font-medium text-gray-500 mb-1 inline-flex items-center gap-1"><BookOpenCheck className="w-3.5 h-3.5" aria-hidden="true" />Free resources</p>
          <ul className="space-y-1">
            {e.resources.map((r) => (
              <li key={r.url} className="text-sm">
                <a href={r.url} target="_blank" rel="noopener noreferrer" className="text-primary-700 hover:underline">{r.label}</a>
                {r.note && <span className="text-gray-600"> — {r.note}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  )
}
