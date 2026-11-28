import { useCallback, useEffect, useState } from 'react'
import { Eye, EyeOff, PauseCircle, Pencil, PlayCircle, Plus, RefreshCw, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate, formatDateTime } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'
import { KIND_LABEL } from '@/pages/portal/Competitions'

/**
 * Competitions students see under Competitions: the weekly web scan that finds
 * them (switched off until started - it costs credit), a manual run, and the
 * list itself, which the owner can add to, correct and hide from.
 */

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const DISCIPLINES: Record<string, string> = {
  any: 'Any discipline', engineering: 'Engineering', computer_science: 'Computer science', management: 'Management',
  commerce: 'Commerce', science: 'Science', design: 'Design', law: 'Law', medicine_pharmacy: 'Medicine & pharmacy', arts: 'Arts',
}

interface Item {
  id: number
  title: string
  organiser: string | null
  kind: string
  mode: string | null
  location: string | null
  eligibility: string | null
  disciplines: string[]
  skills: string[]
  summary: string | null
  prizes: string | null
  team_size: string | null
  fee: string | null
  registration_url: string
  registration_deadline: string | null
  starts_on: string | null
  ends_on: string | null
  status: 'published' | 'hidden'
  source: 'scan' | 'admin'
  open: boolean
}

interface Scan { id: number; status: string; error: string | null; started_at: string; finished_at: string | null; found: number | null; new_count: number | null; manual: boolean }

interface Platform {
  schedule_enabled: boolean
  schedule: { weekday: number; hour: number }
  running: Scan | null
  scans: Scan[]
  items: Item[]
  ai_available: boolean
}

type Filter = 'open' | 'closed' | 'hidden'

export default function CompetitionsAdmin() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<Platform | null>(null)
  const [filter, setFilter] = useState<Filter>('open')
  const [editing, setEditing] = useState<Item | 'new' | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.get<Platform>('/competitions/platform').then((r) => setData(r.data))
      .catch((e) => toast.error(apiError(e, 'Could not load competitions.')))
  }, [toast])
  useEffect(load, [load])
  useEffect(() => {
    if (!data?.running) return
    const t = window.setInterval(load, 20000)
    return () => window.clearInterval(t)
  }, [data?.running, load])

  if (!data) return <p className="text-sm text-gray-400">Loading…</p>
  const on = data.schedule_enabled
  const last = data.scans[0]

  const toggle = async () => {
    if (!on && !(await confirm({
      title: 'Start the weekly competition scan?',
      message: `Every ${DAYS[data.schedule.weekday]} it searches the web for competitions open to students and adds the ones with an official registration link. Each run costs AI credit; the AI Usage page shows how much.`,
      confirmLabel: 'Start weekly scan',
    }))) return
    setBusy(true)
    try {
      const r = await api.put<Platform>('/competitions/platform', { schedule_enabled: !on })
      setData(r.data)
      toast.success(r.data.schedule_enabled ? 'Weekly competition scan started' : 'Weekly competition scan stopped')
    } catch (e) {
      toast.error(apiError(e, 'Could not change the schedule.'))
    } finally {
      setBusy(false)
    }
  }

  const scanNow = async () => {
    if (!(await confirm({ title: 'Search for competitions now?', message: 'It runs in the background and takes a few minutes. It costs AI credit like a weekly run.', confirmLabel: 'Scan now' }))) return
    try {
      await api.post('/competitions/scan')
      toast.success('Scan started. New competitions appear here when it finishes.')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not start a scan.'))
    }
  }

  const setStatus = async (c: Item, status: Item['status']) => {
    try {
      await api.put(`/competitions/${c.id}`, { status })
      toast.success(status === 'hidden' ? `${c.title} hidden from students` : `${c.title} shown to students`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not change it.'))
    }
  }

  const remove = async (c: Item) => {
    if (!(await confirm({ title: `Delete ${c.title}?`, message: 'It is removed for good, with any student’s mark on it. To keep a scan from adding it back, hide it instead.', confirmLabel: 'Delete', tone: 'danger' }))) return
    try {
      await api.delete(`/competitions/${c.id}`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not delete it.'))
    }
  }

  const shown = data.items.filter((c) => (filter === 'hidden' ? c.status === 'hidden' : c.status === 'published' && (filter === 'open') === c.open))
  const count = (f: Filter) => data.items.filter((c) => (f === 'hidden' ? c.status === 'hidden' : c.status === 'published' && (f === 'open') === c.open)).length

  return (
    <div className="space-y-4">
      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold text-gray-900">Weekly competition scan</h2>
            <p className="text-sm text-gray-500 mt-0.5 max-w-2xl">
              Searches every {DAYS[data.schedule.weekday]} from {data.schedule.hour}:00 for hackathons, contests and case competitions open to students.
              Only competitions whose registration link the search actually opened are added.
            </p>
            <p className="text-xs text-gray-500 mt-2">
              {data.running ? 'A scan is running now…'
                : last ? `Last scan ${formatDateTime(last.started_at)}: ${last.status === 'failed' ? `failed (${last.error ?? 'unknown error'})` : `${last.found ?? 0} found, ${last.new_count ?? 0} new`}`
                  : 'No scan has run yet.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={scanNow} disabled={!data.ai_available || !!data.running} className={ghostBtn}
              title={data.ai_available ? undefined : 'No AI key is configured'}>
              <RefreshCw className={cn('w-4 h-4', data.running && 'animate-spin')} aria-hidden="true" />Scan now
            </button>
            <button onClick={toggle} disabled={busy} className={cn(primaryBtn, on && 'bg-gray-700 hover:bg-gray-800')}>
              {on ? <PauseCircle className="w-4 h-4" aria-hidden="true" /> : <PlayCircle className="w-4 h-4" aria-hidden="true" />}
              {on ? 'Stop weekly scan' : 'Start weekly scan'}
            </button>
          </div>
        </div>
      </section>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter competitions">
          {([['open', 'Open'], ['closed', 'Closed'], ['hidden', 'Hidden']] as [Filter, string][]).map(([f, label]) => (
            <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
              className={cn('px-3 py-1 rounded-full text-sm border', filter === f ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200 hover:bg-gray-50')}>
              {label} {count(f)}
            </button>
          ))}
        </div>
        <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add a competition</button>
      </div>

      {shown.length === 0 ? (
        <p className="text-sm text-gray-400 bg-white rounded-xl border border-dashed border-gray-300 p-6 text-center">Nothing here.</p>
      ) : (
        <ul className="space-y-2">
          {shown.map((c) => (
            <li key={c.id} className="bg-white rounded-xl border border-gray-200 p-4 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-gray-900">{c.title}<span className="ml-2 text-xs font-normal text-gray-500">{KIND_LABEL[c.kind] ?? c.kind}</span></p>
                <p className="text-xs text-gray-500">
                  {[c.organiser, c.registration_deadline && `closes ${formatDate(c.registration_deadline)}`,
                    c.disciplines.map((d) => DISCIPLINES[d] ?? d).join(', '), c.source === 'scan' ? 'found by scan' : 'added or edited by you'].filter(Boolean).join(' · ')}
                </p>
                <a href={c.registration_url} target="_blank" rel="noopener noreferrer" className="text-xs text-primary-600 hover:underline break-all">{c.registration_url}</a>
              </div>
              <div className="flex gap-1">
                <button className={ghostBtn} onClick={() => setEditing(c)} aria-label={`Edit ${c.title}`}><Pencil className="w-4 h-4" aria-hidden="true" /></button>
                {c.status === 'published'
                  ? <button className={ghostBtn} onClick={() => setStatus(c, 'hidden')} aria-label={`Hide ${c.title}`}><EyeOff className="w-4 h-4" aria-hidden="true" /></button>
                  : <button className={ghostBtn} onClick={() => setStatus(c, 'published')} aria-label={`Show ${c.title}`}><Eye className="w-4 h-4" aria-hidden="true" /></button>}
                <button className={ghostBtn} onClick={() => remove(c)} aria-label={`Delete ${c.title}`}><Trash2 className="w-4 h-4 text-red-600" aria-hidden="true" /></button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing && <EditModal item={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </div>
  )
}

type Form = Record<string, string>
const TEXT_FIELDS: { key: string; label: string; long?: boolean; type?: string; placeholder?: string }[] = [
  { key: 'title', label: 'Name' },
  { key: 'organiser', label: 'Organiser' },
  { key: 'registration_url', label: 'Official registration link', placeholder: 'https://' },
  { key: 'location', label: 'City (if in person)' },
  { key: 'registration_deadline', label: 'Register by', type: 'date' },
  { key: 'starts_on', label: 'Starts', type: 'date' },
  { key: 'ends_on', label: 'Ends', type: 'date' },
  { key: 'team_size', label: 'Team size', placeholder: 'e.g. 1-4' },
  { key: 'fee', label: 'Fee', placeholder: 'Free, or the amount' },
  { key: 'prizes', label: 'Prizes' },
  { key: 'skills', label: 'Skills it rewards', placeholder: 'Comma-separated' },
  { key: 'eligibility', label: 'Who can enter', long: true },
  { key: 'summary', label: 'Summary', long: true },
]

function EditModal({ item, onClose, onSaved }: { item: Item | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const start: Form = Object.fromEntries(TEXT_FIELDS.map((f) => {
    const v = item ? (item as unknown as Record<string, unknown>)[f.key] : ''
    return [f.key, Array.isArray(v) ? v.join(', ') : (v as string | null) ?? '']
  }))
  const [form, setForm] = useState<Form>(start)
  const [kind, setKind] = useState(item?.kind ?? 'hackathon')
  const [mode, setMode] = useState(item?.mode ?? 'online')
  const [disciplines, setDisciplines] = useState<string[]>(item?.disciplines ?? ['any'])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const dirty = TEXT_FIELDS.some((f) => form[f.key] !== start[f.key]) || kind !== (item?.kind ?? 'hackathon')
    || mode !== (item?.mode ?? 'online') || disciplines.join() !== (item?.disciplines ?? ['any']).join()

  const save = async () => {
    if (form.title.trim().length < 2) { setError('Give it a name.'); return }
    if (!/^https?:\/\//i.test(form.registration_url.trim())) { setError('The registration link must start with http:// or https://'); return }
    setSaving(true)
    setError('')
    const body: Record<string, unknown> = { kind, mode, disciplines: disciplines.length ? disciplines : ['any'] }
    for (const f of TEXT_FIELDS) {
      const v = form[f.key].trim()
      body[f.key] = f.key === 'skills' ? v.split(',').map((s) => s.trim()).filter(Boolean) : v || null
    }
    try {
      if (item) await api.put(`/competitions/${item.id}`, body)
      else await api.post('/competitions', body)
      toast.success(`${form.title.trim()} saved`)
      onSaved()
    } catch (e) {
      setError(apiError(e, 'Could not save it.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={dirty} align="start" panelClassName="w-full max-w-2xl">
      <div className="p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <ModalTitle>{item ? `Edit ${item.title}` : 'Add a competition'}</ModalTitle>
          <ModalClose />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Type</span>
            <select value={kind} onChange={(e) => setKind(e.target.value)} className={inputClass}>
              {Object.entries(KIND_LABEL).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Mode</span>
            <select value={mode} onChange={(e) => setMode(e.target.value)} className={inputClass}>
              <option value="online">Online</option><option value="offline">In person</option><option value="hybrid">Hybrid</option>
            </select>
          </label>
          {TEXT_FIELDS.map((f) => (
            <label key={f.key} className={cn('block', f.long && 'sm:col-span-2')}>
              <span className="block text-sm font-medium text-gray-700 mb-1">{f.label}</span>
              {f.long
                ? <textarea rows={2} value={form[f.key]} maxLength={1000} className={inputClass} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
                : <input type={f.type ?? 'text'} value={form[f.key]} placeholder={f.placeholder} maxLength={500} className={inputClass}
                    onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />}
            </label>
          ))}
        </div>
        <fieldset>
          <legend className="text-sm font-medium text-gray-700 mb-1">Open to</legend>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(DISCIPLINES).map(([d, label]) => {
              const onNow = disciplines.includes(d)
              return (
                <button key={d} type="button" aria-pressed={onNow}
                  onClick={() => setDisciplines(d === 'any' ? ['any'] : onNow ? disciplines.filter((x) => x !== d) : [...disciplines.filter((x) => x !== 'any'), d])}
                  className={cn('px-2.5 py-1 rounded-full text-xs border', onNow ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200')}>
                  {label}
                </button>
              )
            })}
          </div>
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
