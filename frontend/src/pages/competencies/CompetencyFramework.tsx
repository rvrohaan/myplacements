import { useCallback, useEffect, useState } from 'react'
import { EyeOff, Pencil, Plus, RotateCcw, Trash2, Eye, X } from 'lucide-react'
import api from '@/lib/api'
import type { FrameworkRequirement, FrameworkRole, FrameworkView } from '@/types'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'

/**
 * The roles this college prepares students for, and what each one asks of a
 * fresher. Readiness for a role is scored against this list, so the page says
 * so: a change here moves every student's score for that role.
 */

const SOURCE: Record<FrameworkRole['source'], { label: string; className: string }> = {
  standard: { label: 'Standard', className: 'bg-gray-50 text-gray-600 border-gray-200' },
  customised: { label: 'Customised', className: 'bg-blue-50 text-blue-700 border-blue-200' },
  college: { label: 'Your college', className: 'bg-violet-50 text-violet-700 border-violet-200' },
}

const WEIGHTS = [
  { value: 1, label: 'Essential' },
  { value: 0.8, label: 'Important' },
  { value: 0.6, label: 'Useful' },
  { value: 0.4, label: 'Nice to have' },
]

function weightLabel(w: number): string {
  return [...WEIGHTS].sort((a, b) => Math.abs(a.value - w) - Math.abs(b.value - w))[0].label
}

export default function CompetencyFramework() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<FrameworkView | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<FrameworkRole | 'new' | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(() => {
    api.get<FrameworkView>('/competencies')
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load the framework.')))
  }, [])
  useEffect(load, [load])

  const save = async (role: FrameworkRole | null, body: object, ok: string) => {
    if (role?.id) await api.put(`/competencies/${role.id}`, body)
    else await api.post('/competencies', body)
    toast.success(ok)
    load()
  }

  const setHidden = async (role: FrameworkRole, hide: boolean) => {
    setBusy(role.name)
    try {
      await save(role.id ? role : null, {
        name: role.name, programmes: role.programmes, title_keywords: role.title_keywords,
        requirements: role.requirements, active: !hide,
      }, hide ? `${role.name} hidden` : `${role.name} shown again`)
    } catch (e) {
      toast.error(apiError(e, 'Could not change it.'))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (role: FrameworkRole) => {
    const restoring = role.source === 'customised'
    if (!(await confirm({
      title: restoring ? `Go back to the standard ${role.name}?` : `Delete ${role.name}?`,
      message: restoring
        ? 'Your changes are discarded and readiness for this role is scored against the standard profile again.'
        : 'Students targeting this role will be scored against the standard catalogue instead, if it has a match.',
      confirmLabel: restoring ? 'Restore standard' : 'Delete',
      tone: restoring ? 'warning' : 'danger',
    }))) return
    setBusy(role.name)
    try {
      await api.delete(`/competencies/${role.id}`)
      toast.success(restoring ? 'Standard profile restored' : 'Role deleted')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not change it.'))
    } finally {
      setBusy(null)
    }
  }

  if (error) return <p role="alert" className="text-sm text-red-600">{error}</p>
  if (!data) return <p className="text-sm text-gray-400">Loading…</p>

  const own = data.roles.filter((r) => r.source === 'college')
  const standard = data.roles.filter((r) => r.source !== 'college')

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-3xl">
          The roles your students prepare for, and what each asks of a fresher. Every student's readiness for a
          role is scored against this list. Add your own roles for programmes the standard catalogue does not cover,
          or adjust a standard one to how your recruiters actually hire.
        </p>
        {data.can_edit && (
          <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" />Add a role</button>
        )}
      </div>

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-800">Your college's roles</h2>
        {own.length === 0 ? (
          <p className="text-sm text-gray-400 bg-white rounded-xl border border-dashed border-gray-300 p-4">
            None yet. Add one for a programme the standard roles don't fit — an MBA, pharmacy or nursing role, say.
          </p>
        ) : (
          <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {own.map((r) => (
              <RoleCard key={r.name} role={r} canEdit={data.can_edit} busy={busy === r.name}
                onEdit={() => setEditing(r)} onHide={(h) => setHidden(r, h)} onRemove={() => remove(r)} />
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-800">Standard roles</h2>
        <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {standard.map((r) => (
            <RoleCard key={r.name} role={r} canEdit={data.can_edit} busy={busy === r.name}
              onEdit={() => setEditing(r)} onHide={(h) => setHidden(r, h)} onRemove={() => remove(r)} />
          ))}
        </ul>
      </section>

      {editing && (
        <RoleModal role={editing === 'new' ? null : editing} programmes={data.programmes}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            const role = editing === 'new' ? null : editing
            await save(role?.id ? role : null, body, role ? `${body.name} saved` : `${body.name} added`)
            setEditing(null)
          }} />
      )}
    </div>
  )
}

function RoleCard({ role, canEdit, busy, onEdit, onHide, onRemove }: {
  role: FrameworkRole; canEdit: boolean; busy: boolean
  onEdit: () => void; onHide: (hide: boolean) => void; onRemove: () => void
}) {
  const tag = SOURCE[role.source]
  return (
    <li className={cn('bg-white rounded-xl border p-4', role.active ? 'border-gray-200' : 'border-dashed border-gray-300 opacity-70')}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold text-gray-900">{role.name}</h3>
        <span className={cn('px-1.5 py-0.5 rounded border text-[11px] font-medium', tag.className)}>{tag.label}</span>
        {!role.active && (
          <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-gray-200 text-[11px] text-gray-500">
            <EyeOff className="w-3 h-3" aria-hidden="true" />Hidden
          </span>
        )}
      </div>
      <p className="text-xs text-gray-500 mt-0.5">
        {role.programmes.length ? `For ${role.programmes.join(', ')}` : 'For every programme'}
        {role.title_keywords.length > 0 && ` · matches titles with “${role.title_keywords.join('”, “')}”`}
      </p>
      <ul className="mt-3 space-y-1.5">
        {role.requirements.map((q) => (
          <li key={q.label} className="text-sm">
            <span className="font-medium text-gray-800">{q.label}</span>
            <span className="text-xs text-gray-400"> · {weightLabel(q.weight)}</span>
            <p className="text-xs text-gray-500 truncate" title={q.aliases.join(', ')}>Counts: {q.aliases.join(', ')}</p>
          </li>
        ))}
      </ul>
      {canEdit && (
        <div className="flex flex-wrap justify-end gap-2 mt-3">
          {role.source === 'customised' && (
            <button onClick={onRemove} disabled={busy} className={ghostBtn}><RotateCcw className="w-3.5 h-3.5" />Restore standard</button>
          )}
          {role.source === 'college' && (
            <button onClick={onRemove} disabled={busy} className={ghostBtn}><Trash2 className="w-3.5 h-3.5" />Delete</button>
          )}
          <button onClick={() => onHide(role.active)} disabled={busy} className={ghostBtn}>
            {role.active ? <><EyeOff className="w-3.5 h-3.5" />Hide</> : <><Eye className="w-3.5 h-3.5" />Show</>}
          </button>
          {role.active && (
            <button onClick={onEdit} disabled={busy} className={ghostBtn}>
              <Pencil className="w-3.5 h-3.5" />{role.source === 'standard' ? 'Customise' : 'Edit'}
            </button>
          )}
        </div>
      )}
    </li>
  )
}

interface Draft {
  label: string
  aliases: string
  weight: number
}

const splitList = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean)

function RoleModal({ role, programmes, onClose, onSave }: {
  role: FrameworkRole | null
  programmes: string[]
  onClose: () => void
  onSave: (body: { name: string; programmes: string[]; title_keywords: string[]; requirements: FrameworkRequirement[]; active: boolean }) => Promise<void>
}) {
  const isStandard = !!role && role.source !== 'college'
  const [name, setName] = useState(role?.name ?? '')
  const [progs, setProgs] = useState((role?.programmes ?? []).join(', '))
  const [keywords, setKeywords] = useState((role?.title_keywords ?? []).join(', '))
  const [rows, setRows] = useState<Draft[]>(
    (role?.requirements ?? []).map((q) => ({ label: q.label, aliases: q.aliases.join(', '), weight: q.weight })),
  )
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const initial = JSON.stringify([role?.name ?? '', (role?.programmes ?? []).join(', '), (role?.title_keywords ?? []).join(', '),
    (role?.requirements ?? []).map((q) => ({ label: q.label, aliases: q.aliases.join(', '), weight: q.weight }))])
  const dirty = JSON.stringify([name, progs, keywords, rows]) !== initial

  const setRow = (i: number, patch: Partial<Draft>) => { setRows((r) => r.map((x, j) => (j === i ? { ...x, ...patch } : x))); setError('') }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (name.trim().length < 2) { setError('Give the role a name.'); return }
    const requirements = rows
      .filter((r) => r.label.trim() || r.aliases.trim())
      .map((r) => ({ label: r.label.trim(), aliases: splitList(r.aliases), weight: r.weight }))
    const bad = requirements.find((r) => !r.label || !r.aliases.length)
    if (bad) { setError(bad.label ? `Add at least one skill that counts for “${bad.label}”.` : 'Every competency needs a name.'); return }
    if (!requirements.length) { setError('Add at least one competency.'); return }
    setBusy(true)
    try {
      await onSave({ name: name.trim(), programmes: splitList(progs), title_keywords: splitList(keywords), requirements, active: true })
    } catch (err) {
      setError(apiError(err, 'Could not save the role.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={dirty} panelClassName="w-full max-w-2xl max-h-[90vh] overflow-y-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 sticky top-0 bg-white z-10">
        <ModalTitle>{!role ? 'Add a role' : isStandard ? `Customise ${role.name}` : `Edit ${role.name}`}</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={submit} noValidate className="p-6 space-y-4">
        {isStandard && (
          <p className="text-xs text-blue-800 bg-blue-50 border border-blue-200 rounded-lg px-3 py-2">
            Your version replaces the standard {role!.name} for your college only. You can restore the standard one at any time.
          </p>
        )}
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Role name *</span>
          <input value={name} onChange={(e) => { setName(e.target.value); setError('') }} disabled={isStandard}
            maxLength={120} className={inputClass} placeholder="Production Pharmacist" />
        </label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">For programmes</span>
            <input value={progs} onChange={(e) => setProgs(e.target.value)} className={inputClass}
              placeholder={programmes.length ? programmes.slice(0, 3).join(', ') : 'B.Pharm, M.Pharm'} list="framework-programmes" />
            <datalist id="framework-programmes">{programmes.map((p) => <option key={p} value={p} />)}</datalist>
            <span className="block text-[11px] text-gray-400 mt-1">Comma-separated. Leave empty for every programme.</span>
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Job titles that mean this role</span>
            <input value={keywords} onChange={(e) => setKeywords(e.target.value)} className={inputClass}
              placeholder="pharmacist, production chemist" />
            <span className="block text-[11px] text-gray-400 mt-1">Words in a drive's job title, comma-separated.</span>
          </label>
        </div>

        <div className="space-y-2">
          <p className="text-xs font-medium text-gray-500">Competencies * <span className="font-normal text-gray-400">— keep it short; up to 15</span></p>
          {rows.map((r, i) => (
            <div key={i} className="grid grid-cols-1 sm:grid-cols-[1fr_1.4fr_auto_auto] gap-2 items-start bg-gray-50 rounded-lg p-2">
              <input value={r.label} onChange={(e) => setRow(i, { label: e.target.value })} maxLength={120}
                className={inputClass} placeholder="Competency, e.g. GMP" aria-label={`Competency ${i + 1} name`} />
              <input value={r.aliases} onChange={(e) => setRow(i, { aliases: e.target.value })}
                className={inputClass} placeholder="Skills that count: gmp, good manufacturing practice" aria-label={`Competency ${i + 1} skills that count`} />
              <select value={r.weight} onChange={(e) => setRow(i, { weight: Number(e.target.value) })} className={inputClass}
                aria-label={`Competency ${i + 1} importance`}>
                {WEIGHTS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
                {!WEIGHTS.some((w) => w.value === r.weight) && <option value={r.weight}>{weightLabel(r.weight)} ({r.weight})</option>}
              </select>
              <button type="button" onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}
                className="p-2 text-gray-400 hover:text-red-600 justify-self-end" aria-label={`Remove competency ${i + 1}`}>
                <X className="w-4 h-4" />
              </button>
            </div>
          ))}
          {rows.length < 15 && (
            <button type="button" onClick={() => setRows((rs) => [...rs, { label: '', aliases: '', weight: 1 }])} className={ghostBtn}>
              <Plus className="w-3.5 h-3.5" />Add a competency
            </button>
          )}
        </div>

        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </Modal>
  )
}
