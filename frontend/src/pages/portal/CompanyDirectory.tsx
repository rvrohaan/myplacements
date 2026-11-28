import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Building2, CheckCircle2, ChevronLeft, ChevronRight, ExternalLink, MapPin, Search } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { apiError, ErrorNote } from './coach-ui'

/**
 * The national company directory: public profiles of employers, curated by
 * the platform - what they do, where they are, and where they publish their
 * jobs. Search, filter by sector or city, open one for the detail.
 */

export interface DirectoryCard {
  id: number
  name: string
  sector: string | null
  headquarters: string | null
  locations: string | null
  about: string | null
  has_careers_page: boolean
}

export interface DirectoryAccess {
  plan: 'free' | 'premium' | 'gold'
  used: number
  limit: number
  resets_on: string
}

interface DirectoryPage {
  total: number
  offset: number
  items: DirectoryCard[]
  sectors: { sector: string; count: number }[]
  access: DirectoryAccess
  opened: number[]
}

const PAGE = 24

export default function CompanyDirectory() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const sector = params.get('sector') ?? ''
  const location = params.get('location') ?? ''
  const offset = Number(params.get('offset') ?? 0) || 0
  const [typedQ, setTypedQ] = useState(q)
  const [typedLoc, setTypedLoc] = useState(location)
  const [data, setData] = useState<DirectoryPage | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setData(null)
    setError('')
    api.get<DirectoryPage>('/portal/directory', {
      params: { q: q || undefined, sector: sector || undefined, location: location || undefined, offset: offset || undefined },
    })
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load the directory.')))
  }, [q, sector, location, offset])

  const update = (next: Record<string, string>) => {
    const merged = { q, sector, location, ...next }
    const out: Record<string, string> = {}
    for (const [k, v] of Object.entries(merged)) if (v) out[k] = v
    setParams(out, { replace: true })
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Companies</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Employers hiring graduates in India: what they do, where they are, and their official careers pages.
          Open one to see what it’s building and any openings we’ve found.
        </p>
      </div>

      {data && <AllowanceNote access={data.access} />}

      <form
        onSubmit={(e) => { e.preventDefault(); update({ q: typedQ.trim(), location: typedLoc.trim(), offset: '' }) }}
        className="flex flex-wrap gap-2"
      >
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input value={typedQ} onChange={(e) => setTypedQ(e.target.value)} aria-label="Search companies" maxLength={80}
            placeholder="Company, product or technology"
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500" />
        </div>
        <div className="relative w-full sm:w-48">
          <MapPin className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input value={typedLoc} onChange={(e) => setTypedLoc(e.target.value)} aria-label="City" maxLength={80}
            placeholder="City"
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500" />
        </div>
        <button type="submit" className="px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">Search</button>
      </form>

      {data && data.sectors.length > 0 && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by sector">
          <SectorChip active={!sector} onClick={() => update({ sector: '', offset: '' })}>All sectors</SectorChip>
          {data.sectors.map((s) => (
            <SectorChip key={s.sector} active={sector.toLowerCase() === s.sector.toLowerCase()}
              onClick={() => update({ sector: s.sector, offset: '' })}>
              {s.sector} <span className="opacity-60">{s.count}</span>
            </SectorChip>
          ))}
        </div>
      )}

      {error && <ErrorNote text={error} />}
      {!data && !error && <p className="text-sm text-gray-400">Loading…</p>}
      {data && data.items.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <Building2 className="w-8 h-8 text-gray-300 mx-auto mb-2" aria-hidden="true" />
          <p className="text-sm text-gray-600">
            {q || sector || location ? 'No companies match. Try a broader search.' : 'The directory is being put together. Check back soon.'}
          </p>
        </div>
      )}

      {data && data.items.length > 0 && (
        <>
          <p className="text-xs text-gray-500">{data.total} {data.total === 1 ? 'company' : 'companies'}</p>
          <ul className="grid gap-3 sm:grid-cols-2">
            {data.items.map((c) => (
              <li key={c.id} className="bg-white rounded-xl border border-gray-200 hover:border-primary-300 transition-colors">
                <Link to={`/portal/companies/${c.id}`} className="block p-4 h-full">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="font-semibold text-gray-900">{c.name}</h2>
                    {c.sector && <span className="shrink-0 px-1.5 py-0.5 rounded border border-gray-200 bg-gray-50 text-[11px] text-gray-600">{c.sector}</span>}
                  </div>
                  {(c.headquarters || c.locations) && (
                    <p className="text-xs text-gray-500 mt-1 inline-flex items-center gap-1">
                      <MapPin className="w-3 h-3 shrink-0" aria-hidden="true" />
                      <span className="line-clamp-1">{c.locations || c.headquarters}</span>
                    </p>
                  )}
                  {c.about && <p className="text-sm text-gray-600 mt-2 line-clamp-3">{c.about}</p>}
                  <div className="flex flex-wrap gap-x-3 gap-y-1 mt-2 text-xs">
                    {c.has_careers_page && (
                      <span className="text-primary-600 inline-flex items-center gap-1">
                        <ExternalLink className="w-3 h-3" aria-hidden="true" />Official careers page
                      </span>
                    )}
                    {data.opened.includes(c.id) && (
                      <span className="text-green-700 inline-flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" aria-hidden="true" />Opened this month
                      </span>
                    )}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          {data.total > PAGE && (
            <div className="flex items-center justify-between">
              <button disabled={offset === 0} onClick={() => update({ offset: String(Math.max(0, offset - PAGE)) })}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 bg-white text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
                <ChevronLeft className="w-4 h-4" aria-hidden="true" />Previous
              </button>
              <span className="text-xs text-gray-500">{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
              <button disabled={offset + PAGE >= data.total} onClick={() => update({ offset: String(offset + PAGE) })}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 bg-white text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
                Next<ChevronRight className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** How many companies the student can still open this month. */
export function AllowanceNote({ access }: { access: DirectoryAccess }) {
  const left = Math.max(access.limit - access.used, 0)
  const resets = new Date(access.resets_on).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  return (
    <div className={cn('rounded-lg border px-3 py-2 text-sm flex flex-wrap items-center justify-between gap-2',
      left === 0 ? 'border-amber-200 bg-amber-50 text-amber-900' : 'border-gray-200 bg-white text-gray-700')}>
      <span>
        You’ve opened <span className="font-medium">{access.used} of {access.limit}</span> company profiles this month.
        {' '}{left === 0 ? `New ones open again on ${resets}.` : `Reopening one you’ve opened is free.`}
      </span>
      {access.plan !== 'gold' && (
        <Link to="/portal/subscription" className="text-primary-600 hover:underline font-medium">
          {left === 0 ? 'Upgrade to open more' : 'See plans'}
        </Link>
      )}
    </div>
  )
}

function SectorChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick}
      className={cn('px-3 py-1 rounded-full text-sm border',
        active ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200 hover:bg-gray-50')}>
      {children}
    </button>
  )
}
