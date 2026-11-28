import { useCallback, useEffect, useState } from 'react'
import { Eye, EyeOff, Pencil, Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'
import { KIND_LABEL } from '@/pages/portal/Learning'

/**
 * The learning library students see under Learn. It starts from a built-in
 * list of well-known free resources; entries from that list can be edited or
 * hidden, and anything added here can also be deleted.
 */

interface AdminResource {
  id: number; slug: string; title: string; provider: string | null; url: string; kind: string; level: string
  about: string | null; skills: string[]; hours: number | null; cost: 'free' | 'free_certificate_paid'
  status: 'published' | 'draft'; sort_order: number; catalogue: boolean
}

const LEVELS: Record<string, string> = { any: 'Any level', beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced' }

const body = (r: AdminResource) => ({
  title: r.title, provider: r.provider, url: r.url, kind: r.kind, level: r.level, about: r.about, skills: r.skills,
  hours: r.hours, cost: r.cost, status: r.status, sort_order: r.sort_order,
})

export default function LearningAdmin() {
  const toast = useToast()
  const confirm = useConfirm()
  const [items, setItems] = useState<AdminResource[] | null>(null)
  const [editing, setEditing] = useState<AdminResource | 'new' | null>(null)

  const load = useCallback(() => {
    api.get<{ resources: AdminResource[] }>('/learning-resources')
      .then((r) => setItems(r.data.resources))
      .catch((e) => toast.error(apiError(e, 'Could not load the library.')))
  }, [toast])
  useEffect(load, [load])

  const setStatus = async (r: AdminResource, status: AdminResource['status']) => {
    try {
      await api.put(`/learning-resources/${r.id}`, { ...body(r), status })
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not change it.'))
    }
  }
  const remove = async (r: AdminResource) => {
    if (!(await confirm({ title: `Delete ${r.title}?`, message: 'Students lose it, and anyone tracking it loses their progress.', confirmLabel: 'Delete', tone: 'danger' }))) return
    try {
      await api.delete(`/learning-resources/${r.id}`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not delete it.'))
    }
  }

  if (!items) return <p className="text-sm text-gray-400">Loading…</p>
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-3xl">
          Free resources students see under Learn. The skills on each one decide which students it’s recommended to:
          it’s picked for students whose target roles need a skill it covers.
        </p>
        <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add a resource</button>
      </div>
      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs text-gray-500">
            <tr><th className="px-3 py-2">Resource</th><th className="px-3 py-2">Kind</th><th className="px-3 py-2">Skills</th><th className="px-3 py-2 text-right">Actions</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {items.map((r) => (
              <tr key={r.id} className={cn(r.status === 'draft' && 'opacity-60')}>
                <td className="px-3 py-2">
                  <p className="font-medium text-gray-900">{r.title}{r.status === 'draft' && <span className="ml-1.5 text-xs text-gray-500">(hidden)</span>}</p>
                  <p className="text-xs text-gray-500 break-all">{r.url}</p>
                </td>
                <td className="px-3 py-2 text-gray-700">{KIND_LABEL[r.kind] ?? r.kind}</td>
                <td className="px-3 py-2 text-gray-700 text-xs">{r.skills.join(', ')}</td>
                <td className="px-3 py-2">
                  <div className="flex justify-end gap-1">
                    <button className={ghostBtn} onClick={() => setEditing(r)} aria-label={`Edit ${r.title}`}><Pencil className="w-4 h-4" aria-hidden="true" /></button>
                    {r.status === 'published'
                      ? <button className={ghostBtn} onClick={() => setStatus(r, 'draft')} aria-label={`Hide ${r.title}`}><EyeOff className="w-4 h-4" aria-hidden="true" /></button>
                      : <button className={ghostBtn} onClick={() => setStatus(r, 'published')} aria-label={`Show ${r.title}`}><Eye className="w-4 h-4" aria-hidden="true" /></button>}
                    {!r.catalogue && <button className={ghostBtn} onClick={() => remove(r)} aria-label={`Delete ${r.title}`}><Trash2 className="w-4 h-4 text-red-600" aria-hidden="true" /></button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <EditModal resource={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </div>
  )
}

function EditModal({ resource, onClose, onSaved }: { resource: AdminResource | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const [f, setF] = useState(() => ({
    title: resource?.title ?? '', provider: resource?.provider ?? '', url: resource?.url ?? 'https://', kind: resource?.kind ?? 'course',
    level: resource?.level ?? 'any', about: resource?.about ?? '', skills: (resource?.skills ?? []).join(', '),
    hours: resource?.hours ? String(resource.hours) : '', cost: resource?.cost ?? 'free', sort_order: String(resource?.sort_order ?? 100),
  }))
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const set = (k: keyof typeof f, v: string) => { setF({ ...f, [k]: v }); setDirty(true) }

  const save = async () => {
    setSaving(true)
    setError('')
    const payload = {
      title: f.title.trim(), provider: f.provider.trim() || null, url: f.url.trim(), kind: f.kind, level: f.level,
      about: f.about.trim() || null, skills: f.skills.split(',').map((s) => s.trim()).filter(Boolean),
      hours: f.hours ? Number(f.hours) : null, cost: f.cost, status: resource?.status ?? 'published', sort_order: Number(f.sort_order) || 100,
    }
    try {
      if (resource) await api.put(`/learning-resources/${resource.id}`, payload)
      else await api.post('/learning-resources', payload)
      toast.success('Saved')
      onSaved()
    } catch (e) {
      setError(apiError(e, 'Could not save it.'))
    } finally {
      setSaving(false)
    }
  }

  const text = (k: keyof typeof f, label: string, extra: { long?: boolean; placeholder?: string; type?: string } = {}) => (
    <label className={cn('block', extra.long && 'sm:col-span-2')}>
      <span className="block text-sm font-medium text-gray-700 mb-1">{label}</span>
      {extra.long
        ? <textarea rows={2} value={f[k]} onChange={(e) => set(k, e.target.value)} className={inputClass} placeholder={extra.placeholder} />
        : <input type={extra.type ?? 'text'} value={f[k]} onChange={(e) => set(k, e.target.value)} className={inputClass} placeholder={extra.placeholder} />}
    </label>
  )
  return (
    <Modal onClose={onClose} isDirty={dirty} align="start" panelClassName="w-full max-w-2xl">
      <div className="p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <ModalTitle>{resource ? `Edit ${resource.title}` : 'Add a resource'}</ModalTitle>
          <ModalClose />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {text('title', 'Title')}
          {text('provider', 'Made by')}
          {text('url', 'Link', { long: true, placeholder: 'https://' })}
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Kind</span>
            <select value={f.kind} onChange={(e) => set('kind', e.target.value)} className={inputClass}>
              {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Level</span>
            <select value={f.level} onChange={(e) => set('level', e.target.value)} className={inputClass}>
              {Object.entries(LEVELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          {text('skills', 'Skills it teaches (comma-separated)', { long: true, placeholder: 'SQL, PostgreSQL' })}
          {text('about', 'What it is', { long: true })}
          {text('hours', 'Hours to finish (optional)', { type: 'number' })}
          <label className="block">
            <span className="block text-sm font-medium text-gray-700 mb-1">Cost</span>
            <select value={f.cost} onChange={(e) => set('cost', e.target.value)} className={inputClass}>
              <option value="free">Free</option>
              <option value="free_certificate_paid">Free, certificate costs extra</option>
            </select>
          </label>
          {text('sort_order', 'Order (lower shows first)', { type: 'number' })}
        </div>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button onClick={save} disabled={saving} className={primaryBtn}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </div>
    </Modal>
  )
}
