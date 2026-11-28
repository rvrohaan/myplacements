import { useEffect, useState } from 'react'
import { ExternalLink, Lightbulb, Newspaper } from 'lucide-react'
import api from '@/lib/api'
import type { TechDevelopment } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { inputClass } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * MyTechRadar: what employers have published about their own technology, read
 * from their engineering blogs and newsrooms, with the skills it points to
 * marked against the student's own.
 */

type Scope = 'targets' | 'college' | 'all'
interface Item extends TechDevelopment { you_know: string[]; to_learn: string[]; yours: boolean }
interface Feed {
  scope: Scope; counts: Record<Scope, number>; has_targets: boolean; has_college: boolean
  items: Item[]; total: number; page: number; page_size: number
  companies: { name: string; count: number }[]; skills: { name: string; count: number }[]
}

const SCOPES: { key: Scope; label: string }[] = [
  { key: 'targets', label: 'My target employers' },
  { key: 'college', label: 'My college’s employers' },
  { key: 'all', label: 'All employers' },
]
const MATURITY: Record<string, string> = { production: 'In production', pilot: 'Pilot', research: 'Research', announced: 'Announced' }

export default function TechNews() {
  const [feed, setFeed] = useState<Feed | null>(null)
  const [error, setError] = useState('')
  const [scope, setScope] = useState<Scope | null>(null)
  const [company, setCompany] = useState('')
  const [skill, setSkill] = useState('')
  const [page, setPage] = useState(0)

  useEffect(() => {
    api.get<Feed>('/portal/tech-news', { params: { ...(scope ? { scope } : {}), ...(company ? { company } : {}), ...(skill ? { skill } : {}), page } })
      .then((r) => { setFeed(r.data); setError('') })
      .catch((e) => setError(apiError(e, 'Could not load the news.')))
  }, [scope, company, skill, page])

  if (error) return <ErrorNote text={error} />
  if (!feed) return <p className="text-sm text-gray-400">Loading…</p>
  const pages = Math.ceil(feed.total / feed.page_size)
  const pick = (s: Scope) => { setScope(s); setCompany(''); setSkill(''); setPage(0) }

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">MyTechRadar</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          What employers are building, from their own engineering blogs and newsrooms. Knowing it makes a strong interview answer;
          building the project idea makes a stronger one.
        </p>
      </div>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Whose news">
        {SCOPES.filter((s) => (s.key === 'targets' ? feed.has_targets : s.key === 'college' ? feed.has_college : true)).map((s) => (
          <button key={s.key} role="tab" aria-selected={feed.scope === s.key} onClick={() => pick(s.key)}
            className={cn('px-3 py-1.5 rounded-full text-sm border', feed.scope === s.key
              ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
            {s.label} <span className="opacity-70">{feed.counts[s.key]}</span>
          </button>
        ))}
      </div>

      {(feed.companies.length > 1 || feed.skills.length > 0) && (
        <div className="flex flex-wrap gap-3">
          {feed.companies.length > 1 && (
            <select aria-label="Company" value={company} onChange={(e) => { setCompany(e.target.value); setPage(0) }} className={`${inputClass} max-w-xs`}>
              <option value="">Every company</option>
              {feed.companies.map((c) => <option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}
            </select>
          )}
          {feed.skills.length > 0 && (
            <select aria-label="Skill" value={skill} onChange={(e) => { setSkill(e.target.value); setPage(0) }} className={`${inputClass} max-w-xs`}>
              <option value="">Every skill</option>
              {feed.skills.map((s) => <option key={s.name} value={s.name}>{s.name} ({s.count})</option>)}
            </select>
          )}
        </div>
      )}

      {feed.items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <Newspaper className="w-8 h-8 text-gray-300 mx-auto mb-2" aria-hidden="true" />
          <p className="text-sm text-gray-600 font-medium">No news here yet</p>
          <p className="text-sm text-gray-400 mt-1">
            {feed.scope === 'targets'
              ? 'Nothing new from your target employers yet. Try your college’s employers or all of them.'
              : 'We read employers’ engineering blogs every week. New posts will show here.'}
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {feed.items.map((d) => (
            <li key={d.id} className="bg-white rounded-xl border border-gray-200 p-4">
              <p className="text-xs font-medium text-gray-500">
                {d.company}{d.yours && <span className="ml-1.5 text-primary-700">· your target</span>}
              </p>
              <div className="flex flex-wrap items-start justify-between gap-2 mt-0.5">
                <a href={d.source_url} target="_blank" rel="noopener noreferrer"
                  className="font-medium text-gray-900 hover:text-primary-700 inline-flex items-start gap-1">
                  {d.title}<ExternalLink className="w-3.5 h-3.5 mt-1 shrink-0 text-gray-400" aria-hidden="true" />
                </a>
                {d.maturity && <span className="text-[11px] px-1.5 py-0.5 rounded border border-gray-200 bg-gray-50 text-gray-600">{MATURITY[d.maturity] ?? d.maturity}</span>}
              </div>
              <p className="text-xs text-gray-500 mt-0.5">{[d.source_name, d.published_on ? formatDate(d.published_on) : null].filter(Boolean).join(' · ')}</p>
              {d.summary && <p className="text-sm text-gray-700 mt-1.5">{d.summary}</p>}
              {(d.you_know.length > 0 || d.to_learn.length > 0) && (
                <div className="flex flex-wrap gap-1.5 mt-2 text-xs">
                  {d.you_know.map((s) => <span key={s} className="px-2 py-0.5 rounded-full bg-green-50 text-green-800 border border-green-200">You know {s}</span>)}
                  {d.to_learn.map((s) => <span key={s} className="px-2 py-0.5 rounded-full bg-primary-50 text-primary-700">{s}</span>)}
                </div>
              )}
              {d.suggested_project && (
                <p className="mt-2 text-sm text-gray-700 flex items-start gap-1.5">
                  <Lightbulb className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" aria-hidden="true" />
                  <span><span className="font-medium">Project idea:</span> {d.suggested_project}</span>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {pages > 1 && (
        <div className="flex items-center gap-3 text-sm">
          <button disabled={page === 0} onClick={() => setPage(page - 1)} className="text-primary-700 disabled:text-gray-300">Newer</button>
          <span className="text-gray-500">Page {page + 1} of {pages}</span>
          <button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} className="text-primary-700 disabled:text-gray-300">Older</button>
        </div>
      )}
    </div>
  )
}
