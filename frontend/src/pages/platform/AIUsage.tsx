import { useEffect, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import api from '@/lib/api'
import type { AIUsageReport, UsageGroup } from '@/types'
import { cn } from '@/lib/utils'
import { CHART_AXIS, Empty, Panel, SERIES, Stat } from '@/pages/analytics/parts'

/**
 * What the AI costs, from the usage ledger. Built around the number a plan
 * price has to clear: AI spend per active student, projected to a year.
 */

const PERIODS = [7, 30, 90] as const
// Proposed student plan prices (per year), to read the projection against.
const PLANS = [{ name: 'Premium', inr: 999 }, { name: 'Gold', inr: 1999 }]

const inr = (v: number) =>
  v >= 100 ? `₹${Math.round(v).toLocaleString('en-IN')}` : `₹${v.toFixed(2)}`

const FEATURE_LABELS: Record<string, string> = {
  'coach.plan': '30-day & recovery plans',
  'coach.careers': 'Career recommendations',
  'coach.prep_kit': 'Drive prep kits',
  'coach.interview_questions': 'Mock interview questions',
  'coach.evaluate_answer': 'Interview answer evaluation',
  'coach.diagnose_rejection': 'Rejection diagnosis',
  'coach.gd_turn': 'Group discussion turns',
  'coach.gd_evaluate': 'Group discussion evaluation',
  'exam.paper': 'Mock exam papers (new)',
  'radar.scan': 'Opportunity Radar scan',
  'insights.narration': 'Dashboard insights',
  'resume.review': 'Resume review',
  'interview.prep': 'Interview prep (legacy)',
  'student.gap_report': 'Student gap report',
  'company.profile': 'Company profiles',
  'company.interview_questions': 'Company interview questions',
  'hr.email_draft': 'HR email drafts',
  'training.roster_parse': 'Training roster import',
  'daily_update.escalation_reply': 'Escalation replies',
  'matching.role_skills': 'Role skill inference',
}

export default function AIUsage() {
  const [days, setDays] = useState<number>(30)
  const [data, setData] = useState<AIUsageReport | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setData(null)
    setError('')
    api.get<AIUsageReport>('/ai-usage', { params: { days } })
      .then((r) => setData(r.data))
      .catch(() => setError('Could not load AI usage.'))
  }, [days])

  const yearly = data ? data.per_active_user.inr * (365 / data.days) : 0

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-2xl">
          Every Claude call the platform makes, costed at Anthropic's list prices and converted at ₹{data?.usd_inr ?? '…'} per
          dollar. Estimates — the Anthropic invoice is the final word.
        </p>
        <div role="tablist" aria-label="Period" className="inline-flex rounded-lg border border-gray-200 bg-white p-0.5">
          {PERIODS.map((d) => (
            <button key={d} role="tab" aria-selected={days === d} onClick={() => setDays(d)}
              className={cn('px-3 py-1.5 text-sm rounded-md', days === d ? 'bg-primary-600 text-white' : 'text-gray-600 hover:bg-gray-50')}>
              {d} days
            </button>
          ))}
        </div>
      </div>

      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {!data && !error && <p className="text-sm text-gray-400">Loading…</p>}

      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Stat label={`AI spend, last ${data.days} days`} value={inr(data.total.inr)} hint={`$${data.total.usd.toFixed(2)}`} />
            <Stat label="Calls" value={data.calls.toLocaleString('en-IN')} />
            <Stat label="People who used AI" value={data.active_users.toLocaleString('en-IN')} />
            <Stat label="Per person, per year" value={data.active_users ? inr(yearly) : '—'}
              hint={data.active_users ? `Projected from ${inr(data.per_active_user.inr)} over ${data.days} days` : undefined} />
          </div>

          {data.active_users > 0 && (
            <Panel title="Against the proposed student plans"
              note="AI cost per active person, projected to a year, as a share of each plan's annual price. Before payment fees, GST and other running costs.">
              <ul className="space-y-3">
                {PLANS.map((p) => {
                  const share = yearly / p.inr
                  return (
                    <li key={p.name}>
                      <div className="flex justify-between text-sm">
                        <span className="font-medium text-gray-800">{p.name} · ₹{p.inr.toLocaleString('en-IN')}/year</span>
                        <span className={cn('font-semibold', share > 0.5 ? 'text-red-700' : share > 0.25 ? 'text-amber-700' : 'text-green-700')}>
                          {(share * 100).toFixed(share < 0.1 ? 1 : 0)}% of the price goes on AI
                        </span>
                      </div>
                      <div className="h-2 mt-1 rounded-full bg-gray-100 overflow-hidden" aria-hidden="true">
                        <div className="h-full rounded-full" style={{ width: `${Math.min(share * 100, 100)}%`, background: SERIES }} />
                      </div>
                    </li>
                  )
                })}
              </ul>
              <p className="text-[11px] text-gray-400 mt-3">
                Averaged over everyone who used AI; heavy users cost more. Staff calls are included — filter by college to compare.
              </p>
            </Panel>
          )}

          <Panel title="Spend by day">
            {data.by_day.length === 0 ? <Empty>No AI calls in this period.</Empty> : (
              <div className="h-48" role="img" aria-label={`Daily AI spend over ${data.days} days, ${inr(data.total.inr)} in total`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_day.map((d) => ({ day: d.day.slice(5), inr: d.inr }))} margin={{ top: 4, right: 4, bottom: 0, left: -12 }}>
                    <XAxis dataKey="day" tick={CHART_AXIS} tickLine={false} axisLine={{ stroke: '#e5e7eb' }} minTickGap={16} />
                    <YAxis tick={CHART_AXIS} tickLine={false} axisLine={false} tickFormatter={(v: number) => `₹${v}`} />
                    <Tooltip cursor={{ fill: '#f3f4f6' }} formatter={(v: number) => [inr(v), 'Spend']} />
                    <Bar dataKey="inr" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={28} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel title="By feature" note="What the money is spent on — the first place to look for savings or for what a plan should limit.">
              <Breakdown rows={data.by_feature} total={data.total.inr} label={(k) => FEATURE_LABELS[String(k)] ?? String(k)} />
            </Panel>
            <div className="space-y-4">
              <Panel title="By college">
                <Breakdown rows={data.by_college} total={data.total.inr} label={(_, r) => r.name ?? '—'} />
              </Panel>
              <Panel title="By model">
                <Breakdown rows={data.by_model} total={data.total.inr} label={(k) => String(k)} />
              </Panel>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function Breakdown({ rows, total, label }: { rows: UsageGroup[]; total: number; label: (key: UsageGroup['key'], row: UsageGroup) => string }) {
  if (!rows.length) return <Empty>Nothing yet.</Empty>
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-gray-500">
          <th className="font-medium pb-1">Name</th>
          <th className="font-medium pb-1 text-right">Calls</th>
          <th className="font-medium pb-1 text-right">Spend</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={String(r.key)} className="border-t border-gray-100">
            <td className="py-1.5 pr-2">
              <span className="text-gray-800">{label(r.key, r)}</span>
              <div className="h-1 mt-1 rounded-full bg-gray-100 overflow-hidden" aria-hidden="true">
                <div className="h-full rounded-full" style={{ width: `${total ? (r.inr / total) * 100 : 0}%`, background: SERIES }} />
              </div>
            </td>
            <td className="py-1.5 text-right tabular-nums text-gray-600">{r.calls.toLocaleString('en-IN')}</td>
            <td className="py-1.5 text-right tabular-nums font-medium text-gray-900">{inr(r.inr)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
