import { useCallback, useEffect, useState } from 'react'
import { Download, Layers } from 'lucide-react'
import api from '@/lib/api'
import type { CurriculumGapReport, CurriculumGapRow, GapStanding } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'
import { inputClass } from '@/pages/mentoring/mentoring-ui'

/**
 * What the college's employers ask for that its students don't have. For
 * leadership and HoDs: the skills ranked by how many companies want them and
 * how short the cohort is, split by how each student's skill is backed, plus
 * which department each gap sits in.
 */

const STANDINGS: { key: GapStanding; label: string; bar: string; dot: string }[] = [
  { key: 'verified', label: 'Verified', bar: 'bg-green-600', dot: 'bg-green-600' },
  { key: 'college', label: 'College record', bar: 'bg-blue-500', dot: 'bg-blue-500' },
  { key: 'self', label: 'Student’s word only', bar: 'bg-gray-300', dot: 'bg-gray-300' },
  { key: 'missing', label: 'Missing', bar: 'bg-red-500', dot: 'bg-red-500' },
]

/** One hue, light to dark, for the department heat map. */
function heat(pct: number): string {
  if (pct >= 80) return 'bg-red-600 text-white'
  if (pct >= 60) return 'bg-red-400 text-white'
  if (pct >= 40) return 'bg-red-200 text-red-900'
  if (pct >= 20) return 'bg-red-100 text-red-900'
  return 'bg-red-50 text-red-900'
}

function csvCell(v: string | number): string {
  const s = String(v)
  // Neutralise spreadsheet formulas, then quote.
  const safe = /^[=+\-@]/.test(s) ? `'${s}` : s
  return `"${safe.replace(/"/g, '""')}"`
}

export default function CurriculumGaps() {
  const [filters, setFilters] = useState({ batch_year: '', branch: '', programme: '' })
  const [data, setData] = useState<CurriculumGapReport | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    api.get<CurriculumGapReport>('/curriculum/gaps', {
      params: {
        batch_year: filters.batch_year || undefined, branch: filters.branch || undefined,
        programme: filters.programme || undefined,
      },
    })
      .then((r) => { setData(r.data); setError('') })
      .catch((e) => setError(apiError(e, 'Could not build the report.')))
      .finally(() => setLoading(false))
  }, [filters])
  useEffect(load, [load])

  const download = () => {
    if (!data) return
    const head = ['Skill', 'Companies asking', 'Roles', 'Verified %', 'College record %', 'Student’s word only %', 'Missing %', 'Companies']
    const lines = data.skills.map((r) => [r.skill, r.companies, r.roles, r.pct.verified, r.pct.college, r.pct.self, r.pct.missing, r.company_names.join('; ')])
    const csv = [head, ...lines].map((l) => l.map(csvCell).join(',')).join('\n')
    const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `curriculum-gaps${data.cohort.branch ? `-${data.cohort.branch}` : ''}${data.cohort.batch_year ? `-${data.cohort.batch_year}` : ''}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const select = (key: keyof typeof filters, options: (string | number)[], label: string, all: string, locked?: string | null) => (
    <label className="block">
      <span className="block text-xs font-medium text-gray-500 mb-1">{label}</span>
      <select value={locked ?? filters[key]} disabled={!!locked}
        onChange={(e) => setFilters({ ...filters, [key]: e.target.value })} className={cn(inputClass, 'min-w-[10rem]')}>
        {locked ? <option>{locked}</option> : <option value="">{all}</option>}
        {!locked && options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-3xl">
          Skills your employers ask for, ranked by how many companies want them and how far your students fall short.
          Demand comes from live company roles and drives since {data ? formatDate(data.demand.since) : 'last year'}.
        </p>
        <button type="button" onClick={download} disabled={!data || data.skills.length === 0}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          <Download className="w-4 h-4" />Download CSV
        </button>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-wrap items-end gap-3">
        {select('batch_year', data?.filters.batch_years ?? [], 'Batch', 'All batches')}
        {select('branch', data?.filters.branches ?? [], 'Department', 'All departments', data?.locked_branch)}
        {(data?.filters.programmes.length ?? 0) > 0 && select('programme', data!.filters.programmes, 'Degree', 'All degrees')}
        {data && (
          <p className="text-sm text-gray-500 sm:ml-auto" aria-live="polite">
            {loading ? 'Updating…' : <><strong className="text-gray-900 tabular-nums">{data.cohort.students}</strong> students · <strong className="text-gray-900 tabular-nums">{data.demand.companies}</strong> companies asking for <strong className="text-gray-900 tabular-nums">{data.demand.skills}</strong> skills</>}
          </p>
        )}
      </div>

      {error && <ErrorNote text={error} />}
      {data && data.skills.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-600">
          <Layers className="w-6 h-6 text-gray-300 mx-auto mb-2" aria-hidden="true" />
          No employer demand to compare against yet. Add roles with their skills to your companies, or run drives, and the gaps appear here.
        </div>
      )}
      {data && data.skills.length > 0 && data.cohort.students === 0 && (
        <p className="text-sm text-gray-500">No students match these filters.</p>
      )}
      {data && data.skills.length > 0 && data.cohort.students > 0 && (
        <>
          <section className="bg-white rounded-xl border border-gray-200">
            <div className="px-4 pt-4 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-gray-800">Biggest gaps first</h2>
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-600" aria-label="Legend">
                {STANDINGS.map((s) => (
                  <li key={s.key} className="inline-flex items-center gap-1.5"><span className={cn('w-2.5 h-2.5 rounded-sm', s.dot)} />{s.label}</li>
                ))}
              </ul>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm min-w-[640px] mt-3">
                <thead>
                  <tr className="text-left text-xs text-gray-500 border-b border-gray-100">
                    <th className="font-medium px-4 py-2">Skill</th>
                    <th className="font-medium px-4 py-2 text-right">Companies</th>
                    <th className="font-medium px-4 py-2 w-[45%]">Your students</th>
                    <th className="font-medium px-4 py-2 text-right">Missing</th>
                  </tr>
                </thead>
                <tbody>
                  {data.skills.map((r) => <GapRow key={r.skill} r={r} />)}
                </tbody>
              </table>
            </div>
          </section>

          {data.by_branch.rows.length > 1 && (
            <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
              <div>
                <h2 className="font-semibold text-gray-800">Where each gap sits</h2>
                <p className="text-xs text-gray-500">Share of each department’s students missing the top skills entirely.</p>
              </div>
              <div className="overflow-x-auto">
                <table className="text-sm border-separate border-spacing-[2px]">
                  <thead>
                    <tr>
                      <th className="text-left text-xs font-medium text-gray-500 px-2 py-1">Department</th>
                      {data.by_branch.skills.map((s) => (
                        <th key={s} className="text-xs font-medium text-gray-600 px-2 py-1 max-w-[7rem] truncate" title={s}>{s}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.by_branch.rows.map((row) => (
                      <tr key={row.branch}>
                        <th scope="row" className="text-left font-normal text-gray-800 px-2 py-1 whitespace-nowrap">
                          {row.branch} <span className="text-xs text-gray-400">· {row.students}</span>
                        </th>
                        {row.missing_pct.map((p, i) => (
                          <td key={i} className={cn('text-center tabular-nums text-xs font-medium rounded px-2 py-1.5 min-w-[4rem]', heat(p))}
                            title={`${row.branch}: ${p}% missing ${data.by_branch.skills[i]}`}>{p}%</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}

function GapRow({ r }: { r: CurriculumGapRow }) {
  return (
    <tr className="border-t border-gray-100 align-middle">
      <td className="px-4 py-2.5">
        <p className="font-medium text-gray-900">{r.skill}</p>
        <p className="text-xs text-gray-500 truncate max-w-[18rem]" title={r.company_names.join(', ')}>
          {r.company_names.slice(0, 3).join(', ')}{r.companies > 3 && ` +${r.companies - 3} more`}
        </p>
      </td>
      <td className="px-4 py-2.5 text-right tabular-nums text-gray-900">{r.companies}</td>
      <td className="px-4 py-2.5">
        <div className="flex h-3 w-full gap-[2px] rounded-sm overflow-hidden" role="img"
          aria-label={STANDINGS.map((s) => `${s.label} ${r.pct[s.key]}%`).join(', ')}>
          {STANDINGS.map((s) => r.counts[s.key] > 0 && (
            <div key={s.key} className={cn('h-full first:rounded-l-sm last:rounded-r-sm', s.bar)}
              style={{ width: `${r.pct[s.key]}%`, minWidth: 3 }}
              title={`${s.label}: ${r.counts[s.key]} students (${r.pct[s.key]}%)`} />
          ))}
        </div>
      </td>
      <td className={cn('px-4 py-2.5 text-right tabular-nums font-medium', r.pct.missing >= 50 ? 'text-red-700' : 'text-gray-900')}>
        {r.pct.missing}%
      </td>
    </tr>
  )
}
