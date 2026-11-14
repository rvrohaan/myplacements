import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Briefcase, Crosshair, ExternalLink, MapPin, Search } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { apiError, ErrorNote } from './coach-ui'

/**
 * Job and internship openings for students with no college, from the
 * platform's daily web scan. Every one links to where it was published; apply
 * there.
 */

interface Opening {
  id: number
  company_name: string
  role_title: string | null
  lead_type: 'job' | 'internship'
  location: string | null
  work_mode: string | null
  eligibility: string | null
  compensation: string | null
  posted_label: string | null
  posted_at: string | null
  source_name: string | null
  source_url: string | null
  summary: string | null
  discovered_at: string | null
}

const KINDS = [
  { key: '', label: 'All' },
  { key: 'job', label: 'Jobs' },
  { key: 'internship', label: 'Internships' },
] as const

export default function Openings() {
  const [kind, setKind] = useState<'' | 'job' | 'internship'>('')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [items, setItems] = useState<Opening[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setItems(null)
    api.get<Opening[]>('/portal/me/openings', { params: { kind: kind || undefined, q: query || undefined } })
      .then((r) => setItems(r.data))
      .catch((e) => setError(apiError(e, 'Could not load openings.')))
  }, [kind, query])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Job openings</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Fresher jobs and internships found on the web in the last 30 days, each with a link to where it was published.
          Apply on the company’s own site.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Type" className="inline-flex rounded-lg border border-gray-200 bg-white p-0.5">
          {KINDS.map((k) => (
            <button key={k.key} role="tab" aria-selected={kind === k.key} onClick={() => setKind(k.key)}
              className={cn('px-3 py-1.5 text-sm rounded-md', kind === k.key ? 'bg-primary-600 text-white' : 'text-gray-600 hover:bg-gray-50')}>
              {k.label}
            </button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()) }} className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search openings"
            placeholder="Company, role or city" className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500" />
        </form>
      </div>

      {error && <ErrorNote text={error} />}
      {!items && !error && <p className="text-sm text-gray-400">Loading…</p>}
      {items && items.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <Briefcase className="w-8 h-8 text-gray-300 mx-auto mb-2" />
          <p className="text-sm text-gray-600">No openings match right now. New ones are found every day.</p>
        </div>
      )}
      <ul className="space-y-3">
        {items?.map((o) => (
          <li key={o.id} className="bg-white rounded-xl border border-gray-200 p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-xs text-gray-500">{o.company_name}</p>
                <h2 className="font-semibold text-gray-900">{o.role_title ?? 'Opening'}</h2>
              </div>
              <span className={cn('px-1.5 py-0.5 rounded border text-[11px] font-medium shrink-0',
                o.lead_type === 'internship' ? 'bg-violet-50 text-violet-700 border-violet-200' : 'bg-blue-50 text-blue-700 border-blue-200')}>
                {o.lead_type === 'internship' ? 'Internship' : 'Job'}
              </span>
            </div>
            <p className="text-xs text-gray-500 mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
              {o.location && <span className="inline-flex items-center gap-1"><MapPin className="w-3 h-3" aria-hidden="true" />{o.location}</span>}
              {o.work_mode && <span>{o.work_mode}</span>}
              {o.compensation && <span>{o.compensation}</span>}
              {(o.posted_label || o.posted_at) && <span>Posted {o.posted_label ?? formatDate(o.posted_at!)}</span>}
            </p>
            {o.summary && <p className="text-sm text-gray-600 mt-2">{o.summary}</p>}
            {o.eligibility && <p className="text-xs text-gray-500 mt-1">Eligibility: {o.eligibility}</p>}
            <div className="flex flex-wrap items-center gap-3 mt-3">
              {o.source_url && (
                <a href={o.source_url} target="_blank" rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
                  <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />View & apply{o.source_name ? ` on ${o.source_name}` : ''}
                </a>
              )}
              <Link to={`/portal/employers?${new URLSearchParams({ company_name: o.company_name, job_role: o.role_title ?? '' })}`}
                className="inline-flex items-center gap-1.5 text-sm text-primary-600 hover:underline">
                <Crosshair className="w-3.5 h-3.5" aria-hidden="true" />See how ready I am
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
