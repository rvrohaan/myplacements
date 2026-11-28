import { useCallback, useEffect, useState } from 'react'
import { Plus, Trash2, Wand2 } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'
import { AREA_STYLE } from '@/pages/portal/Roadmap'

/**
 * The college's curriculum, semester by semester, for each programme and
 * branch - what students' roadmaps are drawn from. Each course is tagged with
 * the areas it builds; the tags are suggested from the course name and can be
 * corrected with a click.
 */

type Area = keyof typeof AREA_STYLE

interface ProgrammeRow { programme: string; branch: string; students: number; courses: number; template: string | null }
interface Course { id: number; programme: string; branch: string; semester: number; code: string | null; name: string; credits: number | null; areas: Area[] }
interface Listing {
  courses: Course[]
  semesters: number
  template: { key: string; label: string } | null
  can_edit: boolean
  areas: { key: Area; label: string }[]
}

export default function Curriculum() {
  const toast = useToast()
  const confirm = useConfirm()
  const [programmes, setProgrammes] = useState<ProgrammeRow[] | null>(null)
  const [picked, setPicked] = useState<{ programme: string; branch: string } | null>(null)
  const [other, setOther] = useState({ programme: '', branch: '' })
  const [data, setData] = useState<Listing | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<{ programmes: ProgrammeRow[] }>('/curriculum-courses/programmes')
      .then((r) => {
        setProgrammes(r.data.programmes)
        if (r.data.programmes[0]) setPicked({ programme: r.data.programmes[0].programme, branch: r.data.programmes[0].branch })
      })
      .catch((e) => toast.error(apiError(e, 'Could not load programmes.')))
  }, [toast])

  const load = useCallback(() => {
    if (!picked) return
    api.get<Listing>('/curriculum-courses', { params: { programme: picked.programme, branch: picked.branch || undefined } })
      .then((r) => setData(r.data))
      .catch((e) => toast.error(apiError(e, 'Could not load the curriculum.')))
  }, [picked, toast])
  useEffect(load, [load])

  const fromTemplate = async () => {
    if (!picked || !data?.template) return
    if (!(await confirm({
      title: `Start from the ${data.template.label} curriculum?`,
      message: 'It adds a typical set of courses for every semester, with their areas, for you to rename, correct and add to. Nothing is shown as your college’s until you have checked it here.',
      confirmLabel: 'Add typical courses', tone: 'primary',
    }))) return
    setBusy(true)
    try {
      const r = await api.post<{ added: number }>('/curriculum-courses/template', { ...picked, template: data.template.key })
      toast.success(`${r.data.added} courses added. Check and edit them below.`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not add them.'))
    } finally {
      setBusy(false)
    }
  }

  const save = async (c: Course, patch: Partial<Course>) => {
    const next = { ...c, ...patch }
    try {
      const r = await api.put<Course>(`/curriculum-courses/${c.id}`, {
        programme: next.programme, branch: next.branch, semester: next.semester, code: next.code, name: next.name,
        credits: next.credits, areas: next.areas,
      })
      setData((d) => (d ? { ...d, courses: d.courses.map((x) => (x.id === c.id ? r.data : x)) } : d))
    } catch (e) {
      toast.error(apiError(e, 'Could not save that.'))
    }
  }

  const remove = async (c: Course) => {
    if (!(await confirm({ title: `Remove ${c.name}?`, message: 'It is taken off this curriculum and off students’ roadmaps.', confirmLabel: 'Remove', tone: 'danger' }))) return
    try {
      await api.delete(`/curriculum-courses/${c.id}`)
      setData((d) => (d ? { ...d, courses: d.courses.filter((x) => x.id !== c.id) } : d))
    } catch (e) {
      toast.error(apiError(e, 'Could not remove it.'))
    }
  }

  const addMany = async (semester: number, names: string[]) => {
    if (!picked) return
    try {
      for (const name of names) {
        await api.post('/curriculum-courses', { ...picked, semester, name })
      }
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not add the courses.'))
      load()
    }
  }

  if (!programmes) return <p className="text-sm text-gray-400">Loading…</p>

  const semesters = data ? Math.max(data.semesters, ...data.courses.map((c) => c.semester), 1) : 0

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500 max-w-3xl">
        Your college’s courses by semester. Students see them on their roadmap, mapped to problem solving, critical thinking,
        creativity, theory, programming and labs. Areas are suggested from each course’s name; click one to switch it on or off.
      </p>

      <div className="flex flex-wrap gap-2">
        {programmes.map((p) => {
          const on = picked?.programme === p.programme && picked?.branch === p.branch
          return (
            <button key={`${p.programme}|${p.branch}`} onClick={() => setPicked({ programme: p.programme, branch: p.branch })}
              className={cn('px-3 py-1.5 rounded-lg border text-sm text-left', on ? 'border-primary-500 bg-primary-50 text-primary-900' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50')}>
              <span className="font-medium">{p.programme}</span>{p.branch && <> · {p.branch}</>}
              <span className="block text-[11px] text-gray-500">{p.students} students · {p.courses ? `${p.courses} courses` : 'no courses yet'}</span>
            </button>
          )
        })}
        <form className="flex items-end gap-1.5" onSubmit={(e) => {
          e.preventDefault()
          if (other.programme.trim()) setPicked({ programme: other.programme.trim(), branch: other.branch.trim() })
        }}>
          <input aria-label="Programme" value={other.programme} maxLength={80} onChange={(e) => setOther({ ...other, programme: e.target.value })}
            placeholder="Other programme" className={cn(inputClass, 'w-36')} />
          <input aria-label="Branch (optional)" value={other.branch} maxLength={120} onChange={(e) => setOther({ ...other, branch: e.target.value })}
            placeholder="Branch (optional)" className={cn(inputClass, 'w-36')} />
          <button type="submit" className={ghostBtn}>Open</button>
        </form>
      </div>

      {picked && data && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-gray-900">
              {picked.programme}{picked.branch ? ` · ${picked.branch}` : ' · courses common to every branch'}
            </h2>
            {data.can_edit && data.courses.length === 0 && data.template && (
              <button onClick={fromTemplate} disabled={busy} className={primaryBtn}>
                <Wand2 className="w-4 h-4" aria-hidden="true" />Start from a typical {data.template.label.replace(' (typical)', '')}
              </button>
            )}
          </div>
          {picked.branch && (
            <p className="text-xs text-gray-500">Courses common to all branches can be entered once, under the programme with no branch, and show for every branch.</p>
          )}
          {Array.from({ length: semesters }, (_, i) => i + 1).map((sem) => (
            <SemesterBlock key={sem} semester={sem} courses={data.courses.filter((c) => c.semester === sem)} areas={data.areas}
              canEdit={data.can_edit} onSave={save} onRemove={remove} onAdd={(names) => addMany(sem, names)} />
          ))}
        </section>
      )}
    </div>
  )
}

function SemesterBlock({ semester, courses, areas, canEdit, onSave, onRemove, onAdd }: {
  semester: number; courses: Course[]; areas: { key: Area; label: string }[]; canEdit: boolean
  onSave: (c: Course, patch: Partial<Course>) => void; onRemove: (c: Course) => void; onAdd: (names: string[]) => void
}) {
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-medium text-gray-900">Semester {semester}</h3>
        <span className="text-xs text-gray-500">{courses.length} courses</span>
      </div>
      {courses.length > 0 && (
        <ul className="divide-y divide-gray-100 mt-2">
          {courses.map((c) => (
            <li key={c.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm text-gray-800">{c.code && <span className="text-gray-500 mr-1.5">{c.code}</span>}{c.name}</span>
              <span className="flex flex-wrap items-center gap-1">
                {areas.map((a) => {
                  const on = c.areas.includes(a.key)
                  return canEdit ? (
                    <button key={a.key} type="button" aria-pressed={on} aria-label={`${a.label} for ${c.name}`}
                      onClick={() => on && c.areas.length === 1 ? undefined : onSave(c, { areas: on ? c.areas.filter((x) => x !== a.key) : [...c.areas, a.key] })}
                      className={cn('px-1.5 py-0.5 rounded border text-[11px]', on ? AREA_STYLE[a.key] : 'border-dashed border-gray-200 text-gray-400')}>
                      {a.label}
                    </button>
                  ) : on ? <span key={a.key} className={cn('px-1.5 py-0.5 rounded border text-[11px]', AREA_STYLE[a.key])}>{a.label}</span> : null
                })}
                {canEdit && (
                  <button type="button" onClick={() => onRemove(c)} className="p-1 rounded hover:bg-red-50" aria-label={`Remove ${c.name}`}>
                    <Trash2 className="w-3.5 h-3.5 text-red-600" aria-hidden="true" />
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      {canEdit && (adding ? (
        <div className="mt-2 space-y-2">
          <textarea aria-label={`Courses for semester ${semester}`} rows={3} value={text} onChange={(e) => setText(e.target.value)} className={inputClass}
            placeholder={'One course per line, e.g.\nData Structures\nData Structures Lab'} />
          <div className="flex gap-2">
            <button type="button" className={primaryBtn} disabled={!text.trim()}
              onClick={() => { onAdd(text.split('\n').map((s) => s.trim()).filter((s) => s.length >= 2).slice(0, 30)); setText(''); setAdding(false) }}>
              Add courses
            </button>
            <button type="button" className={ghostBtn} onClick={() => { setAdding(false); setText('') }}>Cancel</button>
          </div>
        </div>
      ) : (
        <button type="button" onClick={() => setAdding(true)} className="mt-2 inline-flex items-center gap-1 text-sm text-primary-600 hover:underline">
          <Plus className="w-4 h-4" aria-hidden="true" />Add courses
        </button>
      ))}
    </div>
  )
}
