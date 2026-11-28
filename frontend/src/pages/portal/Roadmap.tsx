import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, ChevronDown, ChevronRight, Circle, Info, Lightbulb, Pencil, Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * The semester-wise career roadmap: the student's courses by semester, mapped
 * to problem solving, critical thinking, creativity, theory, programming and
 * labs; the profile those build up to their current semester; and the
 * milestones for each stage, ticked from what they have actually done.
 */

type Area = 'problem_solving' | 'critical_thinking' | 'creativity' | 'theory' | 'programming' | 'lab'

interface Course { id: number | null; mine: boolean; code: string | null; name: string; credits: number | null; areas: Area[] }
interface Semester { semester: number; stage: string; courses: Course[]; status: 'done' | 'current' | 'ahead' }
interface Milestone { title: string; done: boolean; link: string }
interface Stage { key: string; title: string; about: string; milestones: Milestone[] }

interface RoadmapData {
  programme: string | null
  branch: string | null
  current: number | null
  total: number
  source: 'college' | 'student' | 'template' | null
  label: string | null
  semesters: Semester[]
  stages: Stage[]
  profile: { area: Area; label: string; score: number; share: number }[]
  profile_upto: number | null
  suggestions: { area: Area; label: string; text: string; link: string }[]
  area_labels: Record<Area, string>
  own_count: number
  template: { key: string; label: string } | null
}

export const AREA_STYLE: Record<Area, string> = {
  problem_solving: 'bg-blue-50 text-blue-800 border-blue-200',
  critical_thinking: 'bg-violet-50 text-violet-800 border-violet-200',
  creativity: 'bg-pink-50 text-pink-800 border-pink-200',
  theory: 'bg-gray-100 text-gray-700 border-gray-200',
  programming: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  lab: 'bg-amber-50 text-amber-800 border-amber-200',
}
const BAR: Record<Area, string> = {
  problem_solving: 'bg-blue-500', critical_thinking: 'bg-violet-500', creativity: 'bg-pink-500',
  theory: 'bg-gray-500', programming: 'bg-emerald-500', lab: 'bg-amber-500',
}

export default function Roadmap() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<RoadmapData | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState(false)

  useEffect(() => {
    api.get<RoadmapData>('/portal/me/roadmap')
      .then((r) => {
        setData(r.data)
        setOpen(new Set(r.data.current ? [r.data.current] : [1]))
      })
      .catch((e) => setError(apiError(e, 'Could not load your roadmap.')))
  }, [])

  // Every change returns the whole roadmap, so the profile and suggestions follow it.
  const run = async (call: () => Promise<{ data: RoadmapData }>, failure: string) => {
    try {
      const r = await call()
      setData(r.data)
      return true
    } catch (e) {
      toast.error(apiError(e, failure))
      return false
    }
  }
  const addCourses = (semester: number, names: string[]) =>
    run(() => api.post<RoadmapData>('/portal/me/roadmap/courses', { semester, names }), 'Could not add the courses.')
  const editCourse = (c: Course, patch: { areas?: Area[] }) =>
    run(() => api.put<RoadmapData>(`/portal/me/roadmap/courses/${c.id}`, patch), 'Could not save that.')
  const removeCourse = async (c: Course) => {
    if (!(await confirm({ title: `Remove ${c.name}?`, message: 'It comes off your roadmap. You can add it again any time.', confirmLabel: 'Remove', tone: 'danger' }))) return
    run(() => api.delete<RoadmapData>(`/portal/me/roadmap/courses/${c.id}`), 'Could not remove it.')
  }
  const startFromTypical = async () => {
    if (!(await confirm({
      title: 'Start from the typical list?',
      message: 'The typical courses are copied into your own list. Rename, remove and add courses until it matches what you actually study.',
      confirmLabel: 'Copy the typical list', tone: 'primary',
    }))) return
    if (await run(() => api.post<RoadmapData>('/portal/me/roadmap/courses/template'), 'Could not copy the list.')) {
      setEditing(true)
      toast.success('Copied. Now make it match your real courses.')
    }
  }
  const startEditing = () => {
    setEditing(true)
    setOpen(new Set(data ? data.semesters.map((s) => s.semester) : []))
  }

  if (error) return <ErrorNote text={error} />
  if (!data) return <p className="text-sm text-gray-400">Loading…</p>

  const toggle = (n: number) => setOpen((s) => {
    const next = new Set(s)
    if (next.has(n)) next.delete(n)
    else next.add(n)
    return next
  })
  const hasCourses = data.semesters.some((s) => s.courses.length)
  const stageOf = (key: string) => data.stages.find((s) => s.key === key)!
  const firstOfStage = new Set<number>()
  data.semesters.forEach((s, i) => { if (i === 0 || data.semesters[i - 1].stage !== s.stage) firstOfStage.add(s.semester) })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">My Roadmap</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-2xl">
            Your semesters, what each one’s courses build, and what to do alongside them, from your first semester to placements.
          </p>
        </div>
        {editing
          ? <button onClick={() => setEditing(false)} className={primaryBtn}>Done editing</button>
          : <button onClick={startEditing} className={ghostBtn}><Pencil className="w-4 h-4" aria-hidden="true" />{data.source === 'college' ? 'Add my electives' : 'Edit my courses'}</button>}
      </div>

      {data.source === 'template' && !editing && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 space-y-2">
          <p className="flex gap-2">
            <Info className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            These are the courses a typical {data.label?.replace(' (typical)', '')} has. Your actual courses may differ: add yours so the roadmap is really about you.
          </p>
          <div className="flex flex-wrap gap-2">
            <button onClick={startEditing} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add my courses</button>
            <button onClick={startFromTypical} className={ghostBtn}>Start from this typical list and edit it</button>
          </div>
        </div>
      )}
      {data.source === 'student' && !editing && (
        <p className="text-xs text-gray-500">These are the courses you entered. Use “Edit my courses” to change them.</p>
      )}
      {data.source === 'college' && data.own_count > 0 && (
        <p className="text-xs text-gray-500">Your college’s curriculum, with {data.own_count} {data.own_count === 1 ? 'course' : 'courses'} you added.</p>
      )}
      {!data.programme && !data.semesters.some((s) => s.courses.length) && !editing && (
        <div className="rounded-lg border border-gray-200 bg-white px-4 py-3 text-sm text-gray-700 space-y-2">
          <p>We don’t know your programme yet, so there are no courses here. Add your courses yourself, semester by semester.</p>
          <button onClick={startEditing} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add my courses</button>
        </div>
      )}
      {editing && (
        <p className="rounded-lg border border-primary-200 bg-primary-50 px-4 py-2 text-sm text-primary-900">
          Add your courses under each semester, one per line. Each is tagged with the areas it builds; click a tag on your own course to switch it.
          {data.source === 'template' && data.template && <> Or <button className="underline" onClick={startFromTypical}>copy the typical list</button> and edit it.</>}
        </p>
      )}
      {data.current == null && data.programme && (
        <p className="text-xs text-gray-500">Your current semester isn’t recorded, so every semester is shown as ahead.</p>
      )}

      {hasCourses && (
        <section className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="bg-white rounded-xl border border-gray-200 p-4">
            <h2 className="font-semibold text-gray-900 text-sm">
              What your courses build{data.profile_upto ? ` so far (semesters 1–${data.profile_upto})` : ''}
            </h2>
            <ul className="mt-3 space-y-2">
              {data.profile.map((p) => (
                <li key={p.area} className="text-sm">
                  <div className="flex justify-between text-gray-700"><span>{p.label}</span></div>
                  <div className="h-2 rounded-full bg-gray-100 mt-1" role="meter" aria-label={p.label}
                    aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(p.share * 100)}>
                    <div className={cn('h-2 rounded-full', BAR[p.area])} style={{ width: `${Math.max(p.share * 100, p.score ? 4 : 0)}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          </div>
          <div className="bg-white rounded-xl border border-gray-200 p-4">
            <h2 className="font-semibold text-gray-900 text-sm flex items-center gap-1.5"><Lightbulb className="w-4 h-4 text-amber-500" aria-hidden="true" />Where to add more</h2>
            {data.suggestions.length ? (
              <ul className="mt-3 space-y-2">
                {data.suggestions.map((s) => (
                  <li key={s.area} className="text-sm">
                    <p className="font-medium text-gray-800">{s.label} is lighter in your courses</p>
                    <Link to={s.link} className="text-primary-600 hover:underline">{s.text}</Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-gray-600">Your courses so far build every area in good measure.</p>
            )}
          </div>
        </section>
      )}

      <ol className="space-y-3">
        {data.semesters.map((s) => {
          const stage = stageOf(s.stage)
          const isOpen = open.has(s.semester)
          return (
            <li key={s.semester}>
              {firstOfStage.has(s.semester) && <StageCard stage={stage} />}
              <div className={cn('bg-white rounded-xl border mt-2',
                s.status === 'current' ? 'border-primary-300 ring-1 ring-primary-200' : 'border-gray-200')}>
                <button type="button" onClick={() => toggle(s.semester)} aria-expanded={isOpen}
                  className="w-full flex items-center justify-between gap-2 px-4 py-3 text-left">
                  <span className="font-medium text-gray-900 flex items-center gap-2">
                    {isOpen ? <ChevronDown className="w-4 h-4" aria-hidden="true" /> : <ChevronRight className="w-4 h-4" aria-hidden="true" />}
                    Semester {s.semester}
                    {s.status === 'current' && <span className="px-1.5 py-0.5 rounded bg-primary-600 text-white text-[11px]">You are here</span>}
                    {s.status === 'done' && <span className="text-xs text-gray-500">done</span>}
                  </span>
                  <span className="text-xs text-gray-500">{s.courses.length ? `${s.courses.length} courses` : 'No courses listed'}</span>
                </button>
                {isOpen && (
                  <div className="px-4 pb-4">
                    {editing ? (
                      <EditSemester semester={s.semester} courses={s.courses}
                        showTypical={data.source === 'template'} labels={data.area_labels}
                        onAdd={(names) => addCourses(s.semester, names)} onEdit={editCourse} onRemove={removeCourse} />
                    ) : s.courses.length ? (
                      <ul className="divide-y divide-gray-100">
                        {s.courses.map((c, i) => (
                          <li key={`${c.name}-${i}`} className="py-1.5 flex flex-wrap items-center justify-between gap-2 text-sm">
                            <span className="text-gray-800">{c.code && <span className="text-gray-500 mr-1.5">{c.code}</span>}{c.name}
                              {c.mine && data.source === 'college' && <span className="ml-1.5 text-[11px] text-primary-700">added by you</span>}</span>
                            <span className="flex flex-wrap gap-1">
                              {c.areas.map((a) => (
                                <span key={a} className={cn('px-1.5 py-0.5 rounded border text-[11px]', AREA_STYLE[a])}>{data.area_labels[a]}</span>
                              ))}
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : <p className="text-sm text-gray-500">No courses on record for this semester.</p>}
                  </div>
                )}
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

function StageCard({ stage }: { stage: Stage }) {
  const done = stage.milestones.filter((m) => m.done).length
  return (
    <div className="mt-4 rounded-xl border border-gray-200 bg-gradient-to-br from-gray-50 to-white p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold text-gray-900">{stage.title}</h2>
        <span className="text-xs text-gray-500">{done} of {stage.milestones.length} done</span>
      </div>
      <p className="text-sm text-gray-600">{stage.about}</p>
      <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
        {stage.milestones.map((m) => (
          <li key={m.title} className="text-sm flex items-start gap-1.5">
            {m.done
              ? <CheckCircle2 className="w-4 h-4 text-green-600 shrink-0 mt-0.5" aria-label="Done" />
              : <Circle className="w-4 h-4 text-gray-300 shrink-0 mt-0.5" aria-label="Not yet" />}
            {m.done ? <span className="text-gray-500">{m.title}</span>
              : <Link to={m.link} className="text-gray-800 hover:text-primary-700 hover:underline">{m.title}</Link>}
          </li>
        ))}
      </ul>
    </div>
  )
}


const AREA_ORDER: Area[] = ['problem_solving', 'critical_thinking', 'creativity', 'theory', 'programming', 'lab']

/** One semester in edit mode: the student's own courses can be retagged and
 *  removed; the college's (or the typical ones) are shown but fixed. */
function EditSemester({ semester, courses, showTypical, labels, onAdd, onEdit, onRemove }: {
  semester: number
  courses: Course[]
  showTypical: boolean
  labels: Record<Area, string>
  onAdd: (names: string[]) => Promise<boolean>
  onEdit: (c: Course, patch: { areas: Area[] }) => void
  onRemove: (c: Course) => void
}) {
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const mine = courses.filter((c) => c.mine)
  const fixed = showTypical ? [] : courses.filter((c) => !c.mine)
  const add = async () => {
    const names = text.split('\n').map((n) => n.trim()).filter((n) => n.length >= 2).slice(0, 30)
    if (!names.length) return
    setSaving(true)
    if (await onAdd(names)) setText('')
    setSaving(false)
  }
  return (
    <div className="space-y-2">
      {fixed.length > 0 && (
        <ul className="text-sm text-gray-500">
          {fixed.map((c, i) => <li key={`${c.name}-${i}`} className="py-0.5">{c.name} <span className="text-[11px]">(your college’s)</span></li>)}
        </ul>
      )}
      {mine.length > 0 && (
        <ul className="divide-y divide-gray-100">
          {mine.map((c) => (
            <li key={c.id} className="py-1.5 flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-gray-800">{c.name}</span>
              <span className="flex flex-wrap items-center gap-1">
                {AREA_ORDER.map((a) => {
                  const on = c.areas.includes(a)
                  return (
                    <button key={a} type="button" aria-pressed={on} aria-label={`${labels[a]} for ${c.name}`}
                      onClick={() => { if (!(on && c.areas.length === 1)) onEdit(c, { areas: on ? c.areas.filter((x) => x !== a) : [...c.areas, a] }) }}
                      className={cn('px-1.5 py-0.5 rounded border text-[11px]', on ? AREA_STYLE[a] : 'border-dashed border-gray-200 text-gray-400')}>
                      {labels[a]}
                    </button>
                  )
                })}
                <button type="button" onClick={() => onRemove(c)} className="p-1 rounded hover:bg-red-50" aria-label={`Remove ${c.name}`}>
                  <Trash2 className="w-3.5 h-3.5 text-red-600" aria-hidden="true" />
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <textarea aria-label={`Add courses to semester ${semester}`} rows={2} value={text} onChange={(e) => setText(e.target.value)}
        className={inputClass} placeholder={'One course per line, e.g.\nData Structures\nData Structures Lab'} />
      <button type="button" onClick={add} disabled={saving || !text.trim()} className={ghostBtn}>
        <Plus className="w-4 h-4" aria-hidden="true" />{saving ? 'Adding…' : `Add to semester ${semester}`}
      </button>
    </div>
  )
}
