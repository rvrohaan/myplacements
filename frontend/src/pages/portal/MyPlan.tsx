import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarCheck, Flame, Check, Sparkles, LifeBuoy, ChevronDown, TrendingUp, Clock, Archive } from 'lucide-react'
import api from '@/lib/api'
import type { CareerProfile, PrepPlan, TodayTask, TodayView } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { AREA_STYLES, apiError, ErrorNote, Thinking } from './coach-ui'

export default function MyPlan() {
  const toast = useToast()
  const confirm = useConfirm()
  const [today, setToday] = useState<TodayView | null>(null)
  const [roadmap, setRoadmap] = useState<PrepPlan | null>(null)
  const [recovery, setRecovery] = useState<PrepPlan[]>([])
  const [targets, setTargets] = useState<string[]>([])
  const [role, setRole] = useState('')
  const [minutes, setMinutes] = useState(45)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const refresh = async () => {
    const [t, p] = await Promise.all([api.get<TodayView>('/portal/me/today'), api.get('/portal/me/plan')])
    setToday(t.data)
    setRoadmap(p.data.roadmap)
    setRecovery(p.data.recovery)
  }

  useEffect(() => {
    Promise.all([
      refresh(),
      api.get<CareerProfile>('/portal/me/career').then((r) => {
        const roles = r.data.targets.map((t) => t.role)
        setTargets(roles)
        setRole(roles[0] || '')
      }),
    ])
      .catch(() => setError('Could not load your plan.'))
      .finally(() => setLoading(false))
  }, [])

  const toggle = async (planId: number, taskId: string, done: boolean) => {
    try {
      await api.put(`/portal/me/plans/${planId}/tasks/${taskId}`, { done })
      await refresh()
      if (done) toast.success('Nice work!')
    } catch (err) {
      toast.error(apiError(err, 'Could not update the task.'))
    }
  }

  const generate = async () => {
    if (roadmap && !(await confirm({
      title: 'Start a new plan?',
      message: 'Your current 30-day plan will be archived and a fresh one built from today.',
      confirmLabel: 'Build new plan',
    }))) return
    setGenerating(true)
    setError('')
    try {
      await api.post('/portal/me/plan', { role, minutes_per_day: minutes })
      await refresh()
      toast.success('Your 30-day plan is ready')
    } catch (err) {
      setError(apiError(err, 'Could not build your plan. Please try again.'))
    } finally {
      setGenerating(false)
    }
  }

  const archive = async (plan: PrepPlan) => {
    if (!(await confirm({ title: 'Archive this plan?', message: 'It will leave your daily coach.', confirmLabel: 'Archive' }))) return
    await api.delete(`/portal/me/plans/${plan.id}`)
    await refresh()
  }

  if (loading) return <div className="text-center py-20 text-gray-400">Loading...</div>

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <CalendarCheck className="w-6 h-6 text-primary-600" /> My Plan
        </h1>
        <p className="text-sm text-gray-500">A short session every day beats a long one once a week.</p>
      </div>

      {error && <ErrorNote text={error} />}

      {today && <TodayCard today={today} onToggle={toggle} />}

      {recovery.map((p) => (
        <RecoveryCard key={p.id} plan={p} onToggle={toggle} onArchive={() => archive(p)} />
      ))}

      {/* Roadmap */}
      <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-4">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <h2 className="font-semibold text-gray-900">{roadmap ? roadmap.title : 'Build your 30-day plan'}</h2>
            {roadmap ? (
              <p className="text-xs text-gray-500">
                {roadmap.target_role} · started {formatDate(roadmap.start_date)} · day {roadmap.day_number} of {roadmap.days.length}
                {roadmap.finished && ' · finished 🎉'}
              </p>
            ) : (
              <p className="text-xs text-gray-500">Built around your weakest readiness areas and missing skills.</p>
            )}
          </div>
          {roadmap && (
            <span className="text-sm font-semibold text-gray-700">
              {roadmap.progress.done}/{roadmap.progress.total} tasks
            </span>
          )}
        </div>
        {roadmap?.summary && <p className="text-sm text-gray-600">{roadmap.summary}</p>}
        {roadmap && (
          <div className="h-2 rounded-full bg-gray-100 overflow-hidden">
            <div className="h-full bg-primary-500 rounded-full transition-all" style={{ width: `${(roadmap.progress.done / Math.max(roadmap.progress.total, 1)) * 100}%` }} />
          </div>
        )}

        {targets.length === 0 ? (
          <Link to="/portal/career" className="block text-sm text-primary-600 hover:underline">
            Pick a target role on the Career page first →
          </Link>
        ) : (
          <div className="flex flex-wrap items-end gap-3 pt-1">
            <label className="block">
              <span className="block text-xs font-medium text-gray-500 mb-1">Role</span>
              <select value={role} onChange={(e) => setRole(e.target.value)} disabled={generating}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500">
                {targets.map((t) => <option key={t}>{t}</option>)}
              </select>
            </label>
            <label className="block">
              <span className="block text-xs font-medium text-gray-500 mb-1">Minutes a day</span>
              <select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} disabled={generating}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500">
                {[30, 45, 60, 90].map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            <button onClick={generate} disabled={generating || !role}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-60">
              <Sparkles className="w-4 h-4" />
              {generating ? 'Building...' : roadmap ? 'Start a new plan' : 'Build my plan'}
            </button>
          </div>
        )}
        {generating && <Thinking text="Writing 30 days of focused practice. This takes about a minute..." />}
        {roadmap && !generating && <PlanDays plan={roadmap} onToggle={toggle} />}
      </section>
    </div>
  )
}

function TodayCard({ today, onToggle }: { today: TodayView; onToggle: (planId: number, taskId: string, done: boolean) => void }) {
  const done = today.tasks.filter((t) => t.done).length
  const delta = today.done_this_week - today.done_last_week
  return (
    <section className="rounded-xl border border-primary-200 bg-gradient-to-br from-primary-50 to-white p-4 space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h2 className="font-semibold text-gray-900">Today's {today.minutes ? `${today.minutes}-minute ` : ''}session</h2>
          <p className="text-xs text-gray-500">{done} of {today.tasks.length} done</p>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className="flex items-center gap-1 font-semibold text-orange-600" title="Days in a row with at least one task done">
            <Flame className="w-4 h-4" />{today.streak} day{today.streak === 1 ? '' : 's'}
          </span>
          <span className="flex items-center gap-1 text-gray-600" title="Tasks done this week vs last week">
            <TrendingUp className="w-4 h-4" />
            {today.done_this_week} this week
            {today.done_last_week > 0 && (
              <span className={delta >= 0 ? 'text-green-600' : 'text-gray-400'}>
                ({delta >= 0 ? '+' : ''}{delta} vs last)
              </span>
            )}
          </span>
        </div>
      </div>
      {!today.has_plan ? (
        <p className="text-sm text-gray-500">Build a plan below and your daily tasks will appear here.</p>
      ) : today.tasks.length === 0 ? (
        <p className="text-sm text-gray-500">Your plans are complete. Start a new one to keep going.</p>
      ) : (
        <div className="space-y-2">
          {today.tasks.map((t) => <TaskRow key={`${t.plan_id}-${t.id}`} task={t} done={t.done} onToggle={(d) => onToggle(t.plan_id, t.id, d)} badge={t.plan_kind === 'recovery' ? 'Recovery' : undefined} />)}
        </div>
      )}
    </section>
  )
}

function TaskRow({ task, done, onToggle, badge }: { task: Omit<TodayTask, 'plan_id' | 'plan_kind' | 'plan_title' | 'day' | 'done'>; done: boolean; onToggle: (done: boolean) => void; badge?: string }) {
  return (
    <div className={cn('flex items-start gap-3 bg-white rounded-lg border p-3', done ? 'border-green-200' : 'border-gray-200')}>
      <button
        onClick={() => onToggle(!done)}
        aria-label={done ? `Mark "${task.title}" not done` : `Mark "${task.title}" done`}
        className={cn('w-5 h-5 mt-0.5 rounded-md border flex items-center justify-center shrink-0 transition-colors',
          done ? 'bg-green-500 border-green-500 text-white' : 'border-gray-300 hover:border-primary-500')}
      >
        {done && <Check className="w-3.5 h-3.5" />}
      </button>
      <div className="flex-1 min-w-0">
        <p className={cn('text-sm font-medium', done ? 'text-gray-400 line-through' : 'text-gray-800')}>{task.title}</p>
        {task.detail && <p className="text-xs text-gray-500 mt-0.5">{task.detail}</p>}
      </div>
      <div className="flex flex-col items-end gap-1 shrink-0">
        <span className={cn('px-2 py-0.5 rounded-full text-[11px] font-medium capitalize', AREA_STYLES[task.area] || 'bg-gray-100 text-gray-600')}>{task.area}</span>
        <span className="flex items-center gap-0.5 text-[11px] text-gray-400"><Clock className="w-3 h-3" />{task.minutes}m</span>
        {badge && <span className="text-[10px] font-semibold uppercase text-rose-500">{badge}</span>}
      </div>
    </div>
  )
}

function PlanDays({ plan, onToggle }: { plan: PrepPlan; onToggle: (planId: number, taskId: string, done: boolean) => void }) {
  const weeks: PrepPlan['days'][] = []
  for (let i = 0; i < plan.days.length; i += 7) weeks.push(plan.days.slice(i, i + 7))
  const currentWeek = Math.floor((plan.day_number - 1) / 7)
  const [open, setOpen] = useState<number | null>(currentWeek)
  const doneSet = new Set(plan.completed)
  return (
    <div className="space-y-2">
      {weeks.map((days, w) => {
        const total = days.reduce((n, d) => n + d.tasks.length, 0)
        const done = days.reduce((n, d) => n + d.tasks.filter((t) => doneSet.has(t.id)).length, 0)
        return (
          <div key={w} className="border border-gray-200 rounded-lg overflow-hidden">
            <button onClick={() => setOpen(open === w ? null : w)} className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-gray-50">
              <span className="text-sm font-medium text-gray-800">
                Week {w + 1}{w === currentWeek && <span className="ml-2 text-[11px] text-primary-600 font-semibold">THIS WEEK</span>}
              </span>
              <span className="flex items-center gap-2 text-xs text-gray-500">
                {done}/{total}
                <ChevronDown className={cn('w-4 h-4 transition-transform', open === w && 'rotate-180')} />
              </span>
            </button>
            {open === w && (
              <div className="px-3 pb-3 space-y-3">
                {days.map((d) => (
                  <div key={d.day}>
                    <p className={cn('text-xs font-semibold mb-1.5', d.day === plan.day_number ? 'text-primary-700' : 'text-gray-500')}>
                      Day {d.day}{d.focus && ` · ${d.focus}`}{d.day === plan.day_number && ' (today)'}
                    </p>
                    <div className="space-y-1.5">
                      {d.tasks.map((t) => (
                        <TaskRow key={t.id} task={t} done={doneSet.has(t.id)} onToggle={(v) => onToggle(plan.id, t.id, v)} />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function RecoveryCard({ plan, onToggle, onArchive }: { plan: PrepPlan; onToggle: (planId: number, taskId: string, done: boolean) => void; onArchive: () => void }) {
  const x = plan.extra || {}
  return (
    <section className="bg-white rounded-xl border border-rose-200 p-4 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold text-gray-900 flex items-center gap-2"><LifeBuoy className="w-4 h-4 text-rose-500" />{plan.title}</h2>
          <p className="text-xs text-gray-500">
            7-day recovery plan{x.stage_reached && ` · reached the ${x.stage_reached} stage`} · day {plan.day_number} of {plan.days.length} · {plan.progress.done}/{plan.progress.total} tasks
          </p>
        </div>
        <button onClick={onArchive} className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600"><Archive className="w-3.5 h-3.5" />Archive</button>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
        {!!x.probable_reasons?.length && (
          <div>
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Likely reasons</p>
            <ul className="list-disc pl-4 text-gray-700 space-y-0.5">{x.probable_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          </div>
        )}
        {!!x.competencies?.length && (
          <div>
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Work on</p>
            <ul className="list-disc pl-4 text-gray-700 space-y-0.5">{x.competencies.map((r) => <li key={r}>{r}</li>)}</ul>
          </div>
        )}
      </div>
      {!!x.resources?.length && (
        <div className="text-sm">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Resources</p>
          <ul className="space-y-0.5">{x.resources.map((r) => <li key={r.title}><span className="font-medium text-gray-800">{r.title}</span> <span className="text-gray-500">· {r.why}</span></li>)}</ul>
        </div>
      )}
      {!!x.next_drives?.length && (
        <div className="text-sm">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Next good matches</p>
          <div className="flex flex-wrap gap-2">
            {x.next_drives.map((d) => (
              <Link key={d.drive_id} to={`/portal/drives/${d.drive_id}/kit`} className="px-3 py-1.5 rounded-lg border border-gray-200 hover:border-primary-300 text-xs">
                <span className="font-medium text-gray-800">{d.company_name}</span> · {d.job_role}
                {d.readiness != null && <span className="text-primary-600"> · {d.readiness}% ready</span>}
              </Link>
            ))}
          </div>
        </div>
      )}
      <PlanDays plan={plan} onToggle={onToggle} />
    </section>
  )
}
