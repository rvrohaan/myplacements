import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlarmClock, ArrowDownRight, ArrowRight, ArrowUpRight, CalendarClock, CheckCircle2, LineChart as LineIcon, RotateCcw } from 'lucide-react'
import api from '@/lib/api'
import type { ProgressView, Reassessment } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { CHART_AXIS, SERIES } from '@/pages/analytics/parts'
import { apiError, ErrorNote } from './coach-ui'

/**
 * Where the student sees the loop close: readiness over time, each exam section
 * over time, and the retakes the coach booked - with the score before and the
 * score after, both marked by the server.
 */
export default function Progress() {
  const [data, setData] = useState<ProgressView | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<ProgressView>('/portal/me/progress')
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load your progress.')))
  }, [])

  if (error) return <ErrorNote text={error} />
  if (!data) return <div className="text-sm text-gray-400">Loading…</div>

  const { open, done } = data.reassessments
  const nothingYet = !data.roles.length && !data.sections.length && !open.length && !done.length

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Progress</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          How your readiness is moving, and the retakes your coach has booked. A weak section in a mock
          exam books a retake a week later; the retake shows your score before and after.
        </p>
      </div>

      {nothingYet && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <LineIcon className="w-8 h-8 text-gray-300 mx-auto mb-2" />
          <p className="text-sm text-gray-600 font-medium">Nothing to show yet</p>
          <p className="text-sm text-gray-400 mt-1">
            Set a target role on the <Link to="/portal/career" className="text-primary-600 hover:underline">Career</Link> page
            and take a <Link to="/portal/practice?mode=exam" className="text-primary-600 hover:underline">mock exam</Link>.
          </p>
        </div>
      )}

      {open.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-800">Retakes booked</h2>
          <ul className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {open.map((r) => <OpenRetake key={r.id} r={r} />)}
          </ul>
        </section>
      )}

      {data.roles.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-800">Readiness over time</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {data.roles.map((r) => <RoleTrend key={r.role} role={r.role} points={r.points} />)}
          </div>
        </section>
      )}

      {data.sections.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-800">Mock exam sections</h2>
          <div className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
            {data.sections.map((s) => <SectionRow key={s.topic} topic={s.topic} points={s.points} />)}
          </div>
          <p className="text-xs text-gray-400">From papers marked by MyPlacements. Older self-marked papers are not included.</p>
        </section>
      )}

      {done.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-800">Retakes done</h2>
          <ul className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
            {done.map((r) => <DoneRetake key={r.id} r={r} />)}
          </ul>
        </section>
      )}
    </div>
  )
}

function retakeLink(r: Reassessment): string {
  const q = new URLSearchParams({ mode: 'exam' })
  if (r.company_id) q.set('company', String(r.company_id))
  if (r.job_role) q.set('role', r.job_role)
  return `/portal/practice?${q}`
}

function what(r: Reassessment): string {
  const paper = [r.company, r.job_role].filter(Boolean).join(' · ') || 'General screening paper'
  return r.kind === 'recovery' ? `${paper} — after your rejection` : `${r.topic} · ${paper}`
}

function OpenRetake({ r }: { r: Reassessment }) {
  return (
    <li className={cn('bg-white rounded-xl border p-4', r.overdue ? 'border-red-200' : 'border-gray-200')}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-gray-900">{r.kind === 'recovery' ? 'Company retest' : r.topic}</p>
          <p className="text-xs text-gray-500 mt-0.5 break-words">{what(r)}</p>
        </div>
        {r.overdue ? (
          <span className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-red-200 bg-red-50 text-red-700 text-[11px] font-medium">
            <AlarmClock className="w-3 h-3" aria-hidden="true" />Overdue
          </span>
        ) : (
          <span className="shrink-0 inline-flex items-center gap-1 text-[11px] text-gray-500">
            <CalendarClock className="w-3 h-3" aria-hidden="true" />Due {formatDate(r.due_on)}
          </span>
        )}
      </div>
      <div className="flex items-center justify-between gap-2 mt-3">
        <p className="text-sm text-gray-600">
          {r.baseline != null ? <>Last time: <span className="font-semibold text-gray-900">{Math.round(r.baseline)}%</span></> : 'No earlier score'}
          {r.overdue && <span className="text-xs text-gray-400"> · was due {formatDate(r.due_on)}</span>}
        </p>
        <Link to={retakeLink(r)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
          <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />Retake
        </Link>
      </div>
    </li>
  )
}

function Change({ value }: { value: number | null }) {
  if (value == null) return null
  const up = value > 0
  const flat = value === 0
  const Icon = flat ? ArrowRight : up ? ArrowUpRight : ArrowDownRight
  return (
    <span className={cn('inline-flex items-center gap-0.5 text-sm font-semibold',
      flat ? 'text-gray-500' : up ? 'text-green-700' : 'text-red-700')}>
      <Icon className="w-4 h-4" aria-hidden="true" />
      {up ? '+' : ''}{Math.round(value)}
      <span className="sr-only">{flat ? 'no change' : up ? 'points up' : 'points down'}</span>
    </span>
  )
}

function DoneRetake({ r }: { r: Reassessment }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
      <div className="min-w-0">
        <p className="text-sm font-medium text-gray-900 flex items-center gap-1.5">
          <CheckCircle2 className="w-4 h-4 text-green-600 shrink-0" aria-hidden="true" />
          {r.kind === 'recovery' ? 'Company retest' : r.topic}
        </p>
        <p className="text-xs text-gray-500 break-words">{what(r)}{r.completed_at && ` · ${formatDate(r.completed_at)}`}</p>
      </div>
      <div className="flex items-center gap-3">
        <span className="text-sm text-gray-600 tabular-nums">
          {r.baseline != null ? `${Math.round(r.baseline)}%` : '—'} → <span className="font-semibold text-gray-900">{r.result != null ? `${Math.round(r.result)}%` : '—'}</span>
        </span>
        <Change value={r.change} />
      </div>
    </li>
  )
}

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })
}

function RoleTrend({ role, points }: { role: string; points: ProgressView['roles'][number]['points'] }) {
  const scored = points.filter((p) => p.score != null)
  const latest = scored[scored.length - 1]?.score ?? null
  const first = scored[0]?.score ?? null
  const change = latest != null && first != null && scored.length > 1 ? latest - first : null
  const rows = scored.map((p) => ({ day: shortDate(p.day), score: p.score }))
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs text-gray-500">{role}</p>
          <p className="text-2xl font-bold text-gray-900">{latest != null ? latest : '—'}<span className="text-sm font-normal text-gray-400">/100</span></p>
        </div>
        {change != null && (
          <div className="text-right">
            <Change value={change} />
            <p className="text-[11px] text-gray-400">since {rows[0].day}</p>
          </div>
        )}
      </div>
      {rows.length > 1 ? (
        <div className="h-32 mt-2" role="img" aria-label={`${role} readiness from ${first} to ${latest} over ${rows.length} days`}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={rows} margin={{ top: 6, right: 8, bottom: 0, left: -24 }}>
              <XAxis dataKey="day" tick={CHART_AXIS} tickLine={false} axisLine={{ stroke: '#e5e7eb' }} minTickGap={24} />
              <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tick={CHART_AXIS} tickLine={false} axisLine={false} />
              <Tooltip formatter={(v: number) => [`${v}/100`, 'Readiness']} cursor={{ stroke: '#d1d5db' }} />
              <Area type="monotone" dataKey="score" stroke={SERIES} strokeWidth={2} fill={SERIES} fillOpacity={0.08}
                dot={{ r: 3, fill: SERIES, strokeWidth: 0 }} activeDot={{ r: 5, stroke: '#fff', strokeWidth: 2 }} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="text-xs text-gray-400 mt-2">One day recorded so far. Come back after your next practice to see the line.</p>
      )}
    </div>
  )
}

function SectionRow({ topic, points }: { topic: string; points: ProgressView['sections'][number]['points'] }) {
  const first = points[0]?.pct
  const latest = points[points.length - 1]?.pct
  const rows = points.map((p, i) => ({ i, pct: p.pct, at: shortDate(p.at) }))
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-gray-900 truncate">{topic}</p>
        <p className="text-xs text-gray-500">{points.length} paper{points.length === 1 ? '' : 's'}</p>
      </div>
      {rows.length > 1 && (
        <div className="w-24 h-8 shrink-0" aria-hidden="true">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
              <YAxis domain={[0, 100]} hide />
              <Tooltip formatter={(v: number) => [`${v}%`, topic]} labelFormatter={(_, p) => p?.[0]?.payload?.at ?? ''} />
              <Line type="monotone" dataKey="pct" stroke={SERIES} strokeWidth={2} dot={false} activeDot={{ r: 3 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      <span className="text-sm text-gray-600 tabular-nums w-28 text-right shrink-0">
        {rows.length > 1 ? <>{Math.round(first)}% → </> : null}
        <span className="font-semibold text-gray-900">{Math.round(latest)}%</span>
      </span>
      <span className="w-12 text-right shrink-0">{rows.length > 1 && <Change value={latest - first} />}</span>
    </div>
  )
}
