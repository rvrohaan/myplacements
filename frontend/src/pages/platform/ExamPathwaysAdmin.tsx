import { useCallback, useEffect, useState } from 'react'
import { Eye, EyeOff, Pencil, Plus, Sparkles, X } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'
import { CATEGORY_LABEL } from '@/pages/portal/Exams'

/**
 * The competitive-exam catalogue students see. Starts from a built-in set of
 * stable facts; this year's cycle (dates, this year's site) is kept up to date
 * here, by hand or from an AI check of the official pages.
 */

const DISCIPLINES: Record<string, string> = {
  any: 'Any discipline', engineering: 'Engineering', computer_science: 'Computer science', management: 'Management',
  commerce: 'Commerce', science: 'Science', design: 'Design', law: 'Law', medicine_pharmacy: 'Medicine & pharmacy', arts: 'Arts',
}

interface Resource { label: string; url: string; note?: string }
interface AdminExam {
  id: number
  slug: string
  name: string
  full_name: string | null
  conducting_body: string | null
  category: string
  leads_to: string | null
  who_for: string | null
  disciplines: string[]
  pattern: string | null
  usual_timing: string | null
  official_url: string | null
  resources: Resource[]
  cycle_label: string | null
  cycle_dates: string | null
  cycle_registration: string | null
  cycle_url: string | null
  cycle_checked_on: string | null
  status: 'published' | 'hidden'
}

const TEXT: { key: keyof AdminExam; label: string; long?: boolean; type?: string; placeholder?: string; section?: 'cycle' }[] = [
  { key: 'name', label: 'Short name' },
  { key: 'full_name', label: 'Full name' },
  { key: 'conducting_body', label: 'Conducting body' },
  { key: 'official_url', label: 'Official site', placeholder: 'https://' },
  { key: 'usual_timing', label: 'Usually held', placeholder: 'e.g. Usually in February' },
  { key: 'leads_to', label: 'Leads to', long: true },
  { key: 'who_for', label: 'Who it suits', long: true },
  { key: 'pattern', label: 'How the exam works', long: true },
  { key: 'cycle_label', label: 'Cycle name', placeholder: 'e.g. GATE 2027', section: 'cycle' },
  { key: 'cycle_dates', label: 'Exam date(s)', section: 'cycle' },
  { key: 'cycle_registration', label: 'Registration window', section: 'cycle' },
  { key: 'cycle_url', label: 'Official notice for these dates', placeholder: 'https://', section: 'cycle' },
  { key: 'cycle_checked_on', label: 'Checked on', type: 'date', section: 'cycle' },
]

export default function ExamPathwaysAdmin() {
  const toast = useToast()
  const [items, setItems] = useState<AdminExam[] | null>(null)
  const [ai, setAi] = useState(false)
  const [editing, setEditing] = useState<AdminExam | 'new' | null>(null)

  const load = useCallback(() => {
    api.get<{ items: AdminExam[]; ai_available: boolean }>('/exam-pathways')
      .then((r) => { setItems(r.data.items); setAi(r.data.ai_available) })
      .catch((e) => toast.error(apiError(e, 'Could not load the exams.')))
  }, [toast])
  useEffect(load, [load])

  const setStatus = async (e: AdminExam, status: AdminExam['status']) => {
    try {
      await api.put(`/exam-pathways/${e.id}`, { status })
      load()
    } catch (err) {
      toast.error(apiError(err, 'Could not change it.'))
    }
  }

  if (!items) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-3xl">
          The exams students see under Exams. Facts that rarely change came built in; keep each exam’s current cycle
          (this year’s dates and site) up to date, always with the official notice it came from.
        </p>
        <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add an exam</button>
      </div>
      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs text-gray-500">
            <tr><th className="px-3 py-2">Exam</th><th className="px-3 py-2">Area</th><th className="px-3 py-2">Current cycle</th><th className="px-3 py-2 text-right">Actions</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {items.map((e) => (
              <tr key={e.id} className={cn(e.status === 'hidden' && 'opacity-60')}>
                <td className="px-3 py-2">
                  <p className="font-medium text-gray-900">{e.name}{e.status === 'hidden' && <span className="ml-1.5 text-xs text-gray-500">(hidden)</span>}</p>
                  <p className="text-xs text-gray-500">{e.official_url ?? <span className="text-amber-700">no official site yet</span>}</p>
                </td>
                <td className="px-3 py-2 text-gray-700">{CATEGORY_LABEL[e.category] ?? e.category}</td>
                <td className="px-3 py-2 text-gray-700">
                  {e.cycle_label || e.cycle_dates ? <>{e.cycle_label ?? 'Set'}{e.cycle_checked_on && <span className="text-xs text-gray-500"> · checked {formatDate(e.cycle_checked_on)}</span>}</>
                    : <span className="text-gray-400">Not set</span>}
                </td>
                <td className="px-3 py-2">
                  <div className="flex justify-end gap-1">
                    <button className={ghostBtn} onClick={() => setEditing(e)} aria-label={`Edit ${e.name}`}><Pencil className="w-4 h-4" aria-hidden="true" /></button>
                    {e.status === 'published'
                      ? <button className={ghostBtn} onClick={() => setStatus(e, 'hidden')} aria-label={`Hide ${e.name}`}><EyeOff className="w-4 h-4" aria-hidden="true" /></button>
                      : <button className={ghostBtn} onClick={() => setStatus(e, 'published')} aria-label={`Show ${e.name}`}><Eye className="w-4 h-4" aria-hidden="true" /></button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <EditModal exam={editing === 'new' ? null : editing} aiAvailable={ai}
        onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </div>
  )
}

function EditModal({ exam, aiAvailable, onClose, onSaved }: { exam: AdminExam | null; aiAvailable: boolean; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const start = Object.fromEntries(TEXT.map((f) => [f.key, (exam?.[f.key] as string | null) ?? ''])) as Record<string, string>
  const [form, setForm] = useState(start)
  const [category, setCategory] = useState(exam?.category ?? 'postgraduate')
  const [disciplines, setDisciplines] = useState<string[]>(exam?.disciplines ?? ['any'])
  const [resources, setResources] = useState<Resource[]>(exam?.resources ?? [])
  const [checking, setChecking] = useState(false)
  const [dropped, setDropped] = useState<string[]>([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const dirty = TEXT.some((f) => form[f.key] !== start[f.key]) || category !== (exam?.category ?? 'postgraduate')
    || disciplines.join() !== (exam?.disciplines ?? ['any']).join() || JSON.stringify(resources) !== JSON.stringify(exam?.resources ?? [])

  const check = async () => {
    if (!exam) return
    setChecking(true)
    setError('')
    try {
      const r = await api.post<{ fields: Record<string, string | null>; dropped_links: string[] }>(`/exam-pathways/${exam.id}/check-cycle`)
      const f = r.data.fields
      if (!f.cycle_url) {
        setError('No officially announced dates were found on an official page. Nothing was changed.')
      } else {
        setForm((cur) => ({
          ...cur,
          cycle_label: f.cycle_label ?? cur.cycle_label, cycle_dates: f.cycle_dates ?? '', cycle_registration: f.cycle_registration ?? '',
          cycle_url: f.cycle_url ?? '', cycle_checked_on: f.cycle_checked_on ?? cur.cycle_checked_on,
          official_url: f.official_url ?? cur.official_url,
        }))
        toast.success('Filled in from the official pages. Check them before saving.')
      }
      setDropped(r.data.dropped_links)
    } catch (e) {
      setError(apiError(e, 'Could not check right now.'))
    } finally {
      setChecking(false)
    }
  }

  const save = async () => {
    if (form.name.trim().length < 2) { setError('Give the exam a name.'); return }
    setSaving(true)
    setError('')
    const body: Record<string, unknown> = { category, disciplines: disciplines.length ? disciplines : ['any'],
      resources: resources.filter((r) => r.label.trim() && r.url.trim()) }
    for (const f of TEXT) body[f.key] = form[f.key].trim() || null
    try {
      if (exam) await api.put(`/exam-pathways/${exam.id}`, body)
      else await api.post('/exam-pathways', body)
      toast.success(`${form.name.trim()} saved`)
      onSaved()
    } catch (e) {
      setError(apiError(e, 'Could not save it.'))
    } finally {
      setSaving(false)
    }
  }

  const field = (f: typeof TEXT[number]) => (
    <label key={f.key} className={cn('block', f.long && 'sm:col-span-2')}>
      <span className="block text-sm font-medium text-gray-700 mb-1">{f.label}</span>
      {f.long
        ? <textarea rows={2} value={form[f.key]} maxLength={1500} className={inputClass} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
        : <input type={f.type ?? 'text'} value={form[f.key]} placeholder={f.placeholder} maxLength={500} className={inputClass}
            onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />}
    </label>
  )

  return (
    <Modal onClose={onClose} isDirty={dirty} align="start" panelClassName="w-full max-w-2xl">
      <div className="p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <ModalTitle>{exam ? `Edit ${exam.name}` : 'Add an exam'}</ModalTitle>
          <ModalClose />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {TEXT.filter((f) => !f.section).map(field)}
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Area</span>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className={inputClass}>
              {Object.entries(CATEGORY_LABEL).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </label>
        </div>
        <fieldset>
          <legend className="text-sm font-medium text-gray-700 mb-1">Suits students of</legend>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(DISCIPLINES).map(([d, label]) => {
              const on = disciplines.includes(d)
              return (
                <button key={d} type="button" aria-pressed={on}
                  onClick={() => setDisciplines(d === 'any' ? ['any'] : on ? disciplines.filter((x) => x !== d) : [...disciplines.filter((x) => x !== 'any'), d])}
                  className={cn('px-2.5 py-1 rounded-full text-xs border', on ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200')}>
                  {label}
                </button>
              )
            })}
          </div>
        </fieldset>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-gray-700">Free resources</legend>
          {resources.map((r, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[10rem_1fr_auto]">
              <input aria-label={`Resource ${i + 1} name`} value={r.label} maxLength={80} className={inputClass} placeholder="Name"
                onChange={(e) => setResources(resources.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
              <input aria-label={`Resource ${i + 1} link`} value={r.url} maxLength={500} className={inputClass} placeholder="https://"
                onChange={(e) => setResources(resources.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)))} />
              <button type="button" className={ghostBtn} aria-label={`Remove resource ${i + 1}`} onClick={() => setResources(resources.filter((_, j) => j !== i))}>
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
              <input aria-label={`Resource ${i + 1} note`} value={r.note ?? ''} maxLength={200} className={cn(inputClass, 'sm:col-span-3')} placeholder="What it is (optional)"
                onChange={(e) => setResources(resources.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))} />
            </div>
          ))}
          {resources.length < 10 && (
            <button type="button" className={ghostBtn} onClick={() => setResources([...resources, { label: '', url: '' }])}>
              <Plus className="w-4 h-4" aria-hidden="true" />Add a resource
            </button>
          )}
        </fieldset>
        <fieldset aria-label="This year’s cycle" className="space-y-2 rounded-lg border border-blue-200 bg-blue-50/50 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-gray-700">This year’s cycle</span>
            {exam && aiAvailable && (
              <button type="button" onClick={check} disabled={checking} className={ghostBtn}>
                <Sparkles className="w-4 h-4" aria-hidden="true" />{checking ? 'Reading the official pages…' : 'Check with AI (uses credit)'}
              </button>
            )}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">{TEXT.filter((f) => f.section === 'cycle').map(field)}</div>
          <p className="text-xs text-gray-500">Students see these only with the official notice linked. Leave blank until the dates are officially announced.</p>
          {dropped.length > 0 && <p className="text-xs text-amber-800">Left out links the AI gave but never opened: {dropped.join(', ')}</p>}
        </fieldset>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button onClick={save} disabled={saving} className={primaryBtn}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </div>
    </Modal>
  )
}
