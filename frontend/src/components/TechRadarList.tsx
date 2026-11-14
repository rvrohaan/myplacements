import { useEffect, useState } from 'react'
import { ExternalLink, Lightbulb, Radar } from 'lucide-react'
import api from '@/lib/api'
import type { TechDevelopment } from '@/types'
import { cn, formatDate } from '@/lib/utils'

/**
 * TechRadar items: what an employer has published about its own technology,
 * summarised, with the skills it implies and a project idea. Shared by the
 * staff company page, the student prep kit and Target an Employer.
 */

const MATURITY: Record<string, string> = {
  production: 'In production',
  pilot: 'Pilot',
  research: 'Research',
  announced: 'Announced',
}

export function TechRadarItems({ items, onHide }: { items: TechDevelopment[]; onHide?: (d: TechDevelopment) => void }) {
  return (
    <ul className="space-y-3">
      {items.map((d) => (
        <li key={d.id} className={cn('rounded-lg border border-gray-200 p-3', d.hidden && 'opacity-50')}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <a href={d.source_url} target="_blank" rel="noopener noreferrer"
              className="font-medium text-gray-900 hover:text-primary-700 inline-flex items-start gap-1">
              {d.title}<ExternalLink className="w-3.5 h-3.5 mt-1 shrink-0 text-gray-400" aria-hidden="true" />
            </a>
            {d.maturity && (
              <span className="text-[11px] px-1.5 py-0.5 rounded border border-gray-200 bg-gray-50 text-gray-600">{MATURITY[d.maturity] ?? d.maturity}</span>
            )}
          </div>
          <p className="text-xs text-gray-500 mt-0.5">
            {[d.source_name, d.published_on ? formatDate(d.published_on) : null].filter(Boolean).join(' · ')}
          </p>
          {d.summary && <p className="text-sm text-gray-700 mt-1.5">{d.summary}</p>}
          {d.skills.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2" aria-label="Skills it points to">
              {d.skills.map((s) => (
                <span key={s} className="px-2 py-0.5 rounded-full bg-primary-50 text-primary-700 text-xs">{s}</span>
              ))}
            </div>
          )}
          {d.suggested_project && (
            <p className="mt-2 text-sm text-gray-700 flex items-start gap-1.5">
              <Lightbulb className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" aria-hidden="true" />
              <span><span className="font-medium">Project idea:</span> {d.suggested_project}</span>
            </p>
          )}
          {onHide && (
            <button type="button" onClick={() => onHide(d)} className="mt-2 text-xs text-gray-500 hover:text-red-600">
              {d.hidden ? 'Show to students again' : 'Hide — wrong or irrelevant'}
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}

/** The student-facing panel for one company. Renders nothing until there is
 *  something to show, so a company the radar hasn't read yet adds no noise. */
export function StudentTechRadar({ companyId, companyName }: { companyId?: number | null; companyName?: string | null }) {
  const [items, setItems] = useState<TechDevelopment[] | null>(null)
  const [name, setName] = useState('')

  useEffect(() => {
    if (!companyId && !companyName) return
    api.get<{ company: string; developments: TechDevelopment[] }>('/portal/me/tech-radar', {
      params: companyId ? { company_id: companyId } : { company_name: companyName },
    })
      .then((r) => { setItems(r.data.developments); setName(r.data.company) })
      .catch(() => setItems([]))
  }, [companyId, companyName])

  if (!items || items.length === 0) return null
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
      <div>
        <h2 className="flex items-center gap-1.5 text-sm font-semibold text-gray-800">
          <Radar className="w-4 h-4 text-primary-600" aria-hidden="true" />What {name} is building
        </h2>
        <p className="text-xs text-gray-500">From {name}’s own engineering blog and newsroom. Knowing these is a strong interview answer; building the project idea is a stronger one.</p>
      </div>
      <TechRadarItems items={items} />
    </section>
  )
}
