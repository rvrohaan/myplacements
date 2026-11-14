import { useEffect, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LabelList } from 'recharts'
import api from '@/lib/api'
import type { ReadinessAnalytics as Payload } from '@/types'
import { CHART_AXIS, Empty, Panel, SERIES, Stat } from './parts'

/**
 * The student coach's readiness scores, seen from the placement cell.
 *
 * Two views of one question. By default each student is scored against the
 * role *they* chose as their main target, and students with no target are
 * counted rather than silently scored against something they never picked.
 * Choosing a role scores everyone seeking placement against that role:
 * "how ready is this batch for Data Analyst hiring?"
 *
 * "Assessed" matters as much as the averages: an aptitude average from 8% of
 * the batch says more about who has practised than about the batch.
 */
export default function ReadinessAnalytics({ batchYear }: { batchYear: string }) {
  const [role, setRole] = useState('')
  const [data, setData] = useState<Payload | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    const params: Record<string, string> = {}
    if (batchYear) params.batch_year = batchYear
    if (role) params.role = role
    api
      .get<Payload>('/analytics/readiness', { params })
      .then((r) => setData(r.data))
      .catch(() => setData(null))
      .finally(() => setLoading(false))
  }, [batchYear, role])

  const picker = (
    <select
      value={role}
      onChange={(e) => setRole(e.target.value)}
      aria-label="Score against a role"
      className="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
    >
      <option value="">Each student's own target role</option>
      {(data?.roles ?? []).map((r) => <option key={r} value={r}>Everyone vs {r}</option>)}
    </select>
  )

  if (loading && !data) return <p className="text-center py-20 text-gray-400">Loading readiness…</p>
  if (!data) return <Empty>Could not load readiness.</Empty>

  const h = data.headline
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {picker}
        <p className="text-xs text-gray-500">Students still seeking placement only. Scores come from each student's recorded evidence in the coach.</p>
      </div>

      {h.students === 0 ? (
        <Empty>No students seeking placement{batchYear ? ` in the ${batchYear} batch` : ''}.</Empty>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Stat label="Median readiness" value={h.median != null ? `${h.median}/100` : '—'}
              hint={`${h.scored} of ${h.students} students scored`} />
            <Stat label="Ready (75+)" value={h.ready} hint={`${h.almost} almost there (55–74)`} />
            <Stat label="Building up (<55)" value={h.building} />
            <Stat label="No target role set" value={h.no_target}
              hint={role ? 'Not applicable: everyone is scored against the chosen role' : 'Nudge them to the Career page'} />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Stat label="Have a target role" value={data.engagement.with_target} />
            <Stat label="On an active plan" value={data.engagement.active_plans} />
            <Stat label="Practised in last 7 days" value={data.engagement.practised_7d} />
            <Stat label="Plan tasks done, 7 days" value={data.engagement.tasks_done_7d} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel title="Readiness distribution" note="Students per 10-point band.">
              {h.scored === 0 ? <Empty>Nobody scored yet.</Empty> : (
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={data.histogram} margin={{ top: 16, right: 8, left: -16, bottom: 0 }}>
                    <XAxis dataKey="bucket" tick={CHART_AXIS} tickLine={false} axisLine={{ stroke: '#e5e7eb' }} />
                    <YAxis allowDecimals={false} tick={CHART_AXIS} tickLine={false} axisLine={false} />
                    <Tooltip cursor={{ fill: '#f3f4f6' }} formatter={(v: number) => [v, 'Students']} />
                    <Bar dataKey="students" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={36}>
                      <LabelList dataKey="students" position="top" style={{ fontSize: 11, fill: '#374151' }}
                        formatter={(v: number) => (v ? v : '')} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </Panel>

            <Panel title="By component" note="Average among students assessed on it, and what share of the cohort that is. A low share means the evidence is thin, not that the cohort is weak.">
              <div className="space-y-3">
                {data.components.map((c) => (
                  <div key={c.key}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="text-gray-700">{c.label} <span className="text-gray-400">· {c.weight}%</span></span>
                      <span className="text-gray-900 font-medium">
                        {c.average != null ? c.average : '—'}
                        <span className="text-gray-400 font-normal"> · {Math.round(c.assessed_share * 100)}% assessed</span>
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-gray-100 overflow-hidden">
                      {c.average != null && <div className="h-full rounded-full" style={{ width: `${c.average}%`, background: SERIES }} />}
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel title="Most common skill gaps" note="Skill areas the role asks for that students don't show yet. These are the training modules worth running next.">
              {data.missing_skills.length === 0 ? <Empty>No gaps recorded.</Empty> : (
                <ul className="space-y-2">
                  {data.missing_skills.map((m) => (
                    <li key={m.skill}>
                      <div className="flex justify-between text-xs mb-1">
                        <span className="text-gray-700">{m.skill}</span>
                        <span className="text-gray-900 font-medium">{m.students} <span className="text-gray-400 font-normal">({Math.round(m.share * 100)}%)</span></span>
                      </div>
                      <div className="h-1.5 rounded-full bg-gray-100 overflow-hidden">
                        <div className="h-full rounded-full" style={{ width: `${m.share * 100}%`, background: SERIES }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title="By branch" note="Average readiness of scored students.">
              {data.by_branch.length === 0 ? <Empty>Nobody scored yet.</Empty> : (
                <table className="w-full text-sm">
                  <thead><tr className="text-xs text-gray-400"><th className="text-left font-medium pb-2">Branch</th><th className="text-right font-medium pb-2">Students</th><th className="text-right font-medium pb-2">Average</th></tr></thead>
                  <tbody className="divide-y divide-gray-100">
                    {data.by_branch.map((b) => (
                      <tr key={b.branch}><td className="py-1.5 text-gray-700">{b.branch}</td><td className="py-1.5 text-right text-gray-500">{b.students}</td><td className="py-1.5 text-right font-medium text-gray-900">{b.average}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
          </div>

          <Panel title="Needs attention" note="Lowest readiness first, with the single change that would lift each student most. Coverage shows how much of their score rests on evidence.">
            {data.attention.length === 0 ? <Empty>Nobody scored yet.</Empty> : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm min-w-[640px]">
                  <thead>
                    <tr className="text-xs text-gray-400 text-left">
                      <th className="font-medium pb-2">Student</th><th className="font-medium pb-2">Branch</th>
                      <th className="font-medium pb-2">Role</th><th className="font-medium pb-2 text-right">Score</th>
                      <th className="font-medium pb-2 text-right">Coverage</th><th className="font-medium pb-2 pl-4">Biggest win</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {data.attention.map((a) => (
                      <tr key={a.student_id}>
                        <td className="py-2"><span className="text-gray-900">{a.name}</span> <span className="text-xs text-gray-400">{a.roll_number}</span></td>
                        <td className="py-2 text-gray-600">{a.branch}</td>
                        <td className="py-2 text-gray-600">{a.role}</td>
                        <td className="py-2 text-right font-semibold text-gray-900">{a.score}</td>
                        <td className="py-2 text-right text-gray-500">{Math.round(a.coverage * 100)}%</td>
                        <td className="py-2 pl-4 text-gray-600 text-xs">{a.next_action}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </div>
  )
}
