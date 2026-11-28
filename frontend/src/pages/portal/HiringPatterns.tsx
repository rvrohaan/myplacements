import { useEffect, useState } from 'react'
import { CheckCircle2, History, XCircle } from 'lucide-react'
import api from '@/lib/api'
import { formatDate } from '@/lib/utils'

/**
 * A company's published eligibility and how it has hired at the student's own
 * college, by placement year. Counts only; nobody else is named.
 */

interface Criterion { label: string; ok: boolean }
interface Range { min: number; max: number }
interface Year {
  year: string; drives: number; roles: string[]; branches: string[]; applied: number; selected: number; upcoming: number
  ctc: Range | null; cgpa_cutoff: Range | null; max_backlogs: number | null
}
interface Patterns {
  company: string
  published: {
    company: Criterion[]
    roles: { id: number; title: string; role_type: string; ctc_min: number | null; ctc_max: number | null; stipend: number | null
      location: string | null; apply_deadline: string | null; criteria: Criterion[] }[]
  }
  history: Year[]
  you: { cgpa: number; drives_with_cutoff: number; cleared: number } | null
  selected_total: number
}

const range = (r: Range | null, unit = '') => (r ? (r.min === r.max ? `${r.min}${unit}` : `${r.min}–${r.max}${unit}`) : '—')

function Criteria({ items }: { items: Criterion[] }) {
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((c) => (
        <li key={c.label} className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs border ${c.ok ? 'border-green-200 bg-green-50 text-green-800' : 'border-red-200 bg-red-50 text-red-800'}`}>
          {c.ok ? <CheckCircle2 className="w-3 h-3" aria-hidden="true" /> : <XCircle className="w-3 h-3" aria-hidden="true" />}
          {c.label}<span className="sr-only">{c.ok ? ' (you meet this)' : ' (you don’t meet this yet)'}</span>
        </li>
      ))}
    </ul>
  )
}

/** ``companyBar={false}`` where the page already shows the company's general bar. */
export default function HiringPatterns({ companyId, companyBar = true }: { companyId: number; companyBar?: boolean }) {
  const [data, setData] = useState<Patterns | null>(null)
  useEffect(() => {
    setData(null)
    api.get<Patterns>(`/portal/me/hiring-patterns/${companyId}`).then((r) => setData(r.data)).catch(() => setData(null))
  }, [companyId])
  if (!data) return null
  const { history, you } = data
  const published = companyBar ? data.published : { ...data.published, company: [] }
  if (!history.length && !published.roles.length && !published.company.length) return null

  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-4" aria-label="Eligibility and hiring history">
      <h2 className="font-semibold text-gray-900 flex items-center gap-2">
        <History className="w-4 h-4" aria-hidden="true" />Eligibility and hiring at your college
      </h2>

      {(published.company.length > 0 || published.roles.length > 0) && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-gray-800">What {data.company} asks for now</h3>
          {published.company.length > 0 && <Criteria items={published.company} />}
          {published.roles.map((r) => (
            <div key={r.id} className="rounded-lg border border-gray-100 p-2.5 space-y-1.5">
              <p className="text-sm text-gray-900 font-medium">
                {r.title}
                <span className="ml-2 text-xs text-gray-500 font-normal">
                  {[r.ctc_min != null && range({ min: r.ctc_min, max: r.ctc_max ?? r.ctc_min }, ' LPA'),
                    r.stipend != null && `₹${r.stipend.toLocaleString('en-IN')}/month`, r.location,
                    r.apply_deadline && `apply by ${formatDate(r.apply_deadline)}`].filter(Boolean).join(' · ')}
                </span>
              </p>
              {r.criteria.length > 0 ? <Criteria items={r.criteria} /> : <p className="text-xs text-gray-400">No criteria recorded for this role.</p>}
            </div>
          ))}
        </div>
      )}

      {history.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-gray-800">Past drives at your college</h3>
          {you && (
            <p className="text-sm text-gray-600">
              Your CGPA ({you.cgpa}) cleared the cutoff in {you.cleared} of {you.drives_with_cutoff} {you.drives_with_cutoff === 1 ? 'drive' : 'drives'} that had one.
            </p>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-gray-500 border-b border-gray-100">
                  <th className="py-1.5 pr-3 font-medium">Year</th>
                  <th className="py-1.5 pr-3 font-medium">Roles</th>
                  <th className="py-1.5 pr-3 font-medium">Package</th>
                  <th className="py-1.5 pr-3 font-medium">CGPA cutoff</th>
                  <th className="py-1.5 pr-3 font-medium">Branches</th>
                  <th className="py-1.5 pr-3 font-medium text-right">Applied</th>
                  <th className="py-1.5 font-medium text-right">Selected</th>
                </tr>
              </thead>
              <tbody>
                {history.map((y) => (
                  <tr key={y.year} className="border-b border-gray-50 align-top">
                    <td className="py-1.5 pr-3 whitespace-nowrap text-gray-900">{y.year}{y.upcoming > 0 && <span className="block text-[11px] text-primary-700">{y.upcoming} upcoming</span>}</td>
                    <td className="py-1.5 pr-3 text-gray-700">{y.roles.join(', ') || '—'}</td>
                    <td className="py-1.5 pr-3 whitespace-nowrap text-gray-700">{range(y.ctc, ' LPA')}</td>
                    <td className="py-1.5 pr-3 text-gray-700">{range(y.cgpa_cutoff)}{y.max_backlogs != null && <span className="block text-[11px] text-gray-400">≤ {y.max_backlogs} backlogs</span>}</td>
                    <td className="py-1.5 pr-3 text-gray-700">{y.branches.join(', ') || 'Any'}</td>
                    <td className="py-1.5 pr-3 text-right text-gray-700">{y.applied}</td>
                    <td className="py-1.5 text-right text-gray-900 font-medium">{y.selected}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-gray-400">From your placement office’s records. Placement years run June to May.</p>
        </div>
      ) : (
        <p className="text-sm text-gray-500">{data.company} hasn’t held a drive at your college yet.</p>
      )}
    </section>
  )
}
