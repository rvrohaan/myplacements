import { useCallback, useEffect, useState } from 'react'
import { Download, Eye, EyeOff, Pencil, Plus, Search, Sparkles, Trash2, X } from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'

/**
 * The national company directory students browse. Draft profiles from what
 * the colleges recorded (free) or from the company's own site with AI (costs
 * credit), check them, then publish. Only published profiles reach students.
 */

type Status = 'draft' | 'published' | 'hidden'

type ChannelKind = 'campus_programme' | 'job_portal' | 'internship' | 'social' | 'email' | 'fraud_notice'

interface Channel {
  kind: ChannelKind
  label: string
  url?: string
  email?: string
  note?: string
}

const CHANNEL_KINDS: Record<ChannelKind, string> = {
  campus_programme: 'Campus / fresher hiring programme',
  job_portal: 'Official application portal',
  internship: 'Internship programme',
  social: 'Official careers social page',
  email: 'Official recruitment email',
  fraud_notice: 'Fraud warning from the company',
}

interface AdminProfile {
  id: number
  name: string
  sector: string | null
  about: string | null
  products_services: string | null
  headquarters: string | null
  locations: string | null
  size: string | null
  tech_stack: string | null
  website: string | null
  careers_url: string | null
  engineering_blog_url: string | null
  recruitment_channels: Channel[]
  status: Status
  source: string
  sources: string[]
  ai_drafted_at: string | null
  updated_at: string | null
}

interface Listing {
  items: AdminProfile[]
  counts: Record<Status, number>
  ai_available: boolean
}

const STATUS: Record<Status, { label: string; className: string }> = {
  draft: { label: 'Draft', className: 'bg-amber-50 text-amber-800 border-amber-200' },
  published: { label: 'Published', className: 'bg-green-50 text-green-700 border-green-200' },
  hidden: { label: 'Hidden', className: 'bg-gray-100 text-gray-600 border-gray-300' },
}
const FILTERS: (Status | '')[] = ['draft', 'published', 'hidden', '']

const FIELDS: { key: keyof AdminProfile; label: string; long?: boolean; placeholder?: string }[] = [
  { key: 'name', label: 'Name' },
  { key: 'sector', label: 'Sector', placeholder: 'e.g. IT Services' },
  { key: 'about', label: 'About', long: true, placeholder: 'Two or three plain sentences: what it does and for whom.' },
  { key: 'products_services', label: 'Products and services', long: true, placeholder: 'Comma-separated' },
  { key: 'headquarters', label: 'Headquarters', placeholder: 'City, country' },
  { key: 'locations', label: 'Locations in India', placeholder: 'Comma-separated cities' },
  { key: 'size', label: 'Size', placeholder: 'e.g. 10,000+' },
  { key: 'tech_stack', label: 'Technology', placeholder: 'Comma-separated' },
  { key: 'website', label: 'Website', placeholder: 'https://' },
  { key: 'careers_url', label: 'Careers page', placeholder: 'https://' },
  { key: 'engineering_blog_url', label: 'Engineering blog', placeholder: 'https://' },
]

export default function CompanyDirectoryAdmin() {
  const toast = useToast()
  const confirm = useConfirm()
  const [filter, setFilter] = useState<Status | ''>('draft')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [data, setData] = useState<Listing | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<AdminProfile | 'new' | null>(null)
  const [importing, setImporting] = useState(false)

  const load = useCallback(() => {
    api.get<Listing>('/company-directory', { params: { status: filter || undefined, q: query || undefined } })
      .then((r) => { setData(r.data); setSelected(new Set()) })
      .catch((e) => toast.error(apiError(e, 'Could not load the directory.')))
  }, [filter, query, toast])
  useEffect(load, [load])

  const runImport = async () => {
    setImporting(true)
    try {
      const r = await api.post<{ created: number; filled: number; employers: number }>('/company-directory/import')
      toast.success(`${r.data.created} new drafts; ${r.data.filled} existing profiles filled in, from ${r.data.employers} employers on colleges’ books`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not import.'))
    } finally {
      setImporting(false)
    }
  }

  const setStatus = async (ids: number[], status: Status) => {
    try {
      await api.post('/company-directory/status', { ids, status })
      toast.success(`${ids.length} ${ids.length === 1 ? 'profile' : 'profiles'} ${STATUS[status].label.toLowerCase()}`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not change the status.'))
    }
  }

  const remove = async (p: AdminProfile) => {
    const ok = await confirm({
      title: `Delete ${p.name}?`,
      message: 'The profile is removed for good. To keep it out of the directory but stop a re-import bringing it back, hide it instead.',
      confirmLabel: 'Delete',
      tone: 'danger',
    })
    if (!ok) return
    try {
      await api.delete(`/company-directory/${p.id}`)
      toast.success(`${p.name} deleted`)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not delete.'))
    }
  }

  const items = data?.items ?? []
  const allSelected = items.length > 0 && items.every((p) => selected.has(p.id))
  const toggle = (id: number) => setSelected((s) => {
    const next = new Set(s)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    return next
  })

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500 max-w-3xl">
        The company directory every student sees under <span className="font-medium text-gray-700">Companies</span>.
        Drafts come from the public fields colleges recorded (never notes, packages or contacts) or from the company’s own site with AI.
        Check a draft, then publish it.
      </p>

      <div className="flex flex-wrap items-center gap-2">
        <button onClick={runImport} disabled={importing} className={ghostBtn}>
          <Download className="w-4 h-4" aria-hidden="true" />{importing ? 'Importing…' : 'Draft from colleges’ companies'}
        </button>
        <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" aria-hidden="true" />Add a company</button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter by status">
          {FILTERS.map((f) => (
            <button key={f || 'all'} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
              className={cn('px-3 py-1 rounded-full text-sm border', filter === f ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200 hover:bg-gray-50')}>
              {f ? STATUS[f].label : 'All'}{f && data ? ` ${data.counts[f]}` : ''}
            </button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()) }} className="relative flex-1 min-w-[180px] max-w-xs">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search profiles" placeholder="Name or sector"
            className={cn(inputClass, 'pl-9')} />
        </form>
      </div>

      {selected.size > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-primary-200 bg-primary-50 px-3 py-2 text-sm">
          <span className="text-primary-900">{selected.size} selected</span>
          <button onClick={() => setStatus([...selected], 'published')} className={ghostBtn}><Eye className="w-4 h-4" aria-hidden="true" />Publish</button>
          <button onClick={() => setStatus([...selected], 'hidden')} className={ghostBtn}><EyeOff className="w-4 h-4" aria-hidden="true" />Hide</button>
          <button onClick={() => setStatus([...selected], 'draft')} className={ghostBtn}>Back to draft</button>
        </div>
      )}

      {!data ? <p className="text-sm text-gray-400">Loading…</p> : items.length === 0 ? (
        <p className="text-sm text-gray-400 bg-white rounded-xl border border-dashed border-gray-300 p-6 text-center">
          No profiles here. {filter === 'draft' && 'Draft some from the colleges’ companies, or add one.'}
        </p>
      ) : (
        <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs text-gray-500">
              <tr>
                <th className="px-3 py-2 w-8">
                  <input type="checkbox" aria-label="Select all" checked={allSelected}
                    onChange={() => setSelected(allSelected ? new Set() : new Set(items.map((p) => p.id)))} />
                </th>
                <th className="px-3 py-2">Company</th>
                <th className="px-3 py-2">Sector</th>
                <th className="px-3 py-2">Filled in</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {items.map((p) => {
                const filled = FIELDS.filter((f) => p[f.key]).length
                return (
                  <tr key={p.id} className="align-top">
                    <td className="px-3 py-2"><input type="checkbox" aria-label={`Select ${p.name}`} checked={selected.has(p.id)} onChange={() => toggle(p.id)} /></td>
                    <td className="px-3 py-2">
                      <p className="font-medium text-gray-900">{p.name}</p>
                      <p className="text-xs text-gray-500">
                        from {p.source}{p.ai_drafted_at && ` · AI draft ${formatDate(p.ai_drafted_at)}`}
                        {!p.careers_url && <span className="text-amber-700"> · no careers page</span>}
                      </p>
                    </td>
                    <td className="px-3 py-2 text-gray-700">{p.sector ?? <span className="text-gray-400">—</span>}</td>
                    <td className="px-3 py-2 text-gray-700">{filled}/{FIELDS.length}</td>
                    <td className="px-3 py-2">
                      <span className={cn('px-1.5 py-0.5 rounded border text-[11px] font-medium', STATUS[p.status].className)}>{STATUS[p.status].label}</span>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex justify-end gap-1">
                        {p.status !== 'published' && (
                          <button onClick={() => setStatus([p.id], 'published')} className={ghostBtn} title="Publish"><Eye className="w-4 h-4" aria-hidden="true" /><span className="sr-only">Publish {p.name}</span></button>
                        )}
                        <button onClick={() => setEditing(p)} className={ghostBtn} title="Edit"><Pencil className="w-4 h-4" aria-hidden="true" /><span className="sr-only">Edit {p.name}</span></button>
                        <button onClick={() => remove(p)} className={ghostBtn} title="Delete"><Trash2 className="w-4 h-4 text-red-600" aria-hidden="true" /><span className="sr-only">Delete {p.name}</span></button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {editing && (
        <EditModal profile={editing === 'new' ? null : editing} aiAvailable={!!data?.ai_available}
          onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />
      )}
    </div>
  )
}

type Form = Record<string, string>

function EditModal({ profile, aiAvailable, onClose, onSaved }: {
  profile: AdminProfile | null; aiAvailable: boolean; onClose: () => void; onSaved: () => void
}) {
  const toast = useToast()
  const initial: Form = Object.fromEntries(FIELDS.map((f) => [f.key, (profile?.[f.key] as string | null) ?? '']))
  const [form, setForm] = useState<Form>(initial)
  const [saving, setSaving] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [channels, setChannels] = useState<Channel[]>(profile?.recruitment_channels ?? [])
  const [sources, setSources] = useState<string[]>(profile?.sources ?? [])
  const [dropped, setDropped] = useState<string[]>([])
  const [error, setError] = useState('')
  const dirty = FIELDS.some((f) => form[f.key] !== initial[f.key])
    || JSON.stringify(channels) !== JSON.stringify(profile?.recruitment_channels ?? [])

  const draft = async () => {
    if (!profile) return
    setDrafting(true)
    setError('')
    try {
      const r = await api.post<{ fields: Record<string, string | null> & { recruitment_channels?: Channel[] }; sources: string[]; dropped_links: string[] }>(
        `/company-directory/${profile.id}/draft`)
      // Fill only what is empty: the draft never overwrites what someone typed.
      setForm((f) => {
        const next = { ...f }
        for (const field of FIELDS) {
          const v = r.data.fields[field.key]
          if (typeof v === 'string' && v && !next[field.key].trim()) next[field.key] = v
        }
        return next
      })
      const drafted = r.data.fields.recruitment_channels ?? []
      if (drafted.length) setChannels((c) => (c.length ? c : drafted))
      setSources(r.data.sources)
      setDropped(r.data.dropped_links)
      toast.success('Draft filled in the empty fields. Check it against the sources before saving.')
    } catch (e) {
      setError(apiError(e, 'Could not draft this profile.'))
    } finally {
      setDrafting(false)
    }
  }

  const save = async (status?: Status) => {
    if (!form.name.trim()) { setError('Give the company a name.'); return }
    setSaving(true)
    setError('')
    const body: Record<string, string | null> = {}
    for (const f of FIELDS) body[f.key] = form[f.key].trim() || null
    const payload: Record<string, unknown> = { ...body }
    payload.recruitment_channels = channels
      .filter((c) => (c.url ?? c.email ?? '').trim())
      .map((c) => ({ ...c, label: c.label.trim(), note: c.note?.trim() || undefined }))
    if (status) payload.status = status
    try {
      if (profile) await api.put(`/company-directory/${profile.id}`, payload)
      else await api.post('/company-directory', payload)
      toast.success(`${form.name.trim()} saved`)
      onSaved()
    } catch (e) {
      setError(apiError(e, 'Could not save.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={dirty} align="start" panelClassName="w-full max-w-2xl">
      <div className="p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <ModalTitle>{profile ? `Edit ${profile.name}` : 'Add a company'}</ModalTitle>
          <ModalClose />
        </div>

        {profile && aiAvailable && (
          <div className="rounded-lg border border-violet-200 bg-violet-50 p-3 text-sm text-violet-900 flex flex-wrap items-center justify-between gap-2">
            <span>Fill the empty fields from the company’s own website. Uses a few web searches (roughly ₹10–25).</span>
            <button onClick={draft} disabled={drafting} className={ghostBtn}>
              <Sparkles className="w-4 h-4" aria-hidden="true" />{drafting ? 'Reading their site…' : 'Draft with AI'}
            </button>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          {FIELDS.map((f) => (
            <label key={f.key} className={cn('block', f.long && 'sm:col-span-2')}>
              <span className="block text-sm font-medium text-gray-700 mb-1">{f.label}</span>
              {f.long ? (
                <textarea rows={3} value={form[f.key]} placeholder={f.placeholder} maxLength={2000}
                  onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} className={inputClass} />
              ) : (
                <input value={form[f.key]} placeholder={f.placeholder} maxLength={500}
                  onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} className={inputClass} />
              )}
            </label>
          ))}
        </div>

        <ChannelsEditor channels={channels} onChange={setChannels} website={form.website} />

        {sources.length > 0 && (
          <details className="text-xs text-gray-600">
            <summary className="cursor-pointer">Pages the AI draft was written from ({sources.length})</summary>
            <ul className="mt-1 space-y-0.5 break-all">
              {sources.map((s) => <li key={s}><a href={s} target="_blank" rel="noopener noreferrer" className="text-primary-600 hover:underline">{s}</a></li>)}
            </ul>
          </details>
        )}
        {dropped.length > 0 && (
          <p className="text-xs text-amber-800">Left out {dropped.length} link{dropped.length === 1 ? '' : 's'} the AI gave but never opened: {dropped.join(', ')}</p>
        )}
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}

        <div className="flex flex-wrap justify-end gap-2">
          <ModalCancelButton />
          <button onClick={() => save()} disabled={saving} className={ghostBtn}>Save{profile ? '' : ' as draft'}</button>
          {profile?.status !== 'published' && (
            <button onClick={() => save('published')} disabled={saving} className={primaryBtn}>Save and publish</button>
          )}
        </div>
      </div>
    </Modal>
  )
}

function ChannelsEditor({ channels, onChange, website }: { channels: Channel[]; onChange: (c: Channel[]) => void; website: string }) {
  const set = (i: number, patch: Partial<Channel>) => onChange(channels.map((c, j) => (j === i ? { ...c, ...patch } : c)))
  const domain = website.replace(/^https?:\/\/(www\.)?/, '').split('/')[0]
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-gray-700">Official recruitment channels</legend>
      <p className="text-xs text-gray-500">
        Public ways to apply beyond the careers page. Only the company’s own channels, never a person’s contact or a job board.
        A recruitment email must be on the company’s own domain{domain ? ` (${domain})` : ''}, never Gmail or similar.
      </p>
      {channels.map((c, i) => (
        <div key={i} className="grid gap-2 sm:grid-cols-[11rem_1fr_1.4fr_auto] items-start rounded-lg border border-gray-200 p-2">
          <select aria-label={`Channel ${i + 1} kind`} value={c.kind} className={inputClass}
            onChange={(e) => {
              const kind = e.target.value as ChannelKind
              set(i, kind === 'email' ? { kind, email: c.email ?? c.url ?? '', url: undefined } : { kind, url: c.url ?? '', email: undefined })
            }}>
            {(Object.keys(CHANNEL_KINDS) as ChannelKind[]).map((k) => <option key={k} value={k}>{CHANNEL_KINDS[k]}</option>)}
          </select>
          <input aria-label={`Channel ${i + 1} name`} value={c.label} maxLength={80} className={inputClass}
            placeholder="Name, e.g. TCS NQT" onChange={(e) => set(i, { label: e.target.value })} />
          <input aria-label={`Channel ${i + 1} ${c.kind === 'email' ? 'email' : 'link'}`} maxLength={500} className={inputClass}
            value={(c.kind === 'email' ? c.email : c.url) ?? ''} placeholder={c.kind === 'email' ? 'campus@company.com' : 'https://'}
            onChange={(e) => set(i, c.kind === 'email' ? { email: e.target.value } : { url: e.target.value })} />
          <button type="button" onClick={() => onChange(channels.filter((_, j) => j !== i))} className={ghostBtn} aria-label={`Remove channel ${i + 1}`}>
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
          <input aria-label={`Channel ${i + 1} note`} value={c.note ?? ''} maxLength={200} className={cn(inputClass, 'sm:col-span-4')}
            placeholder="Note for students (optional), e.g. For final-year B.E./B.Tech, held twice a year" onChange={(e) => set(i, { note: e.target.value })} />
        </div>
      ))}
      {channels.length < 12 && (
        <button type="button" onClick={() => onChange([...channels, { kind: 'campus_programme', label: '', url: '' }])} className={ghostBtn}>
          <Plus className="w-4 h-4" aria-hidden="true" />Add a channel
        </button>
      )}
    </fieldset>
  )
}
