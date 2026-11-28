import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Award, BadgeCheck, Briefcase, Clock, ExternalLink, FolderGit2, Medal, Pencil, Plus, ScrollText, Send,
  Trash2, TriangleAlert, UserRound, Building2,
} from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import type { Achievement, AchievementKind, AchievementStatus } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'
import GitHubCard from './GitHubCard'

/**
 * The student's projects, internships and certifications, each one something a
 * member of staff can check. Verified items are what the passport and the
 * recruiter view lead with, so the page is built around getting them checked:
 * add a link, send it for verification, fix it if it comes back.
 */

export const KINDS: Record<AchievementKind, { label: string; icon: typeof Award; org: string }> = {
  project: { label: 'Project', icon: FolderGit2, org: 'Guide or team (optional)' },
  internship: { label: 'Internship', icon: Briefcase, org: 'Company' },
  certification: { label: 'Certification', icon: Award, org: 'Issued by' },
  competition: { label: 'Competition', icon: Medal, org: 'Event or organiser' },
  publication: { label: 'Publication', icon: ScrollText, org: 'Journal or conference' },
}

export const STATUS: Record<AchievementStatus, { label: string; className: string; icon: typeof Award }> = {
  verified: { label: 'Verified', className: 'bg-green-50 text-green-700 border-green-200', icon: BadgeCheck },
  pending: { label: 'Waiting for review', className: 'bg-amber-50 text-amber-700 border-amber-200', icon: Clock },
  rejected: { label: 'Not accepted', className: 'bg-red-50 text-red-700 border-red-200', icon: TriangleAlert },
  unreviewed: { label: 'Not checked yet', className: 'bg-gray-50 text-gray-600 border-gray-200', icon: UserRound },
}

export function StatusTag({ status }: { status: AchievementStatus }) {
  const s = STATUS[status]
  const Icon = s.icon
  return (
    <span className={cn('inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[11px] font-medium', s.className)}>
      <Icon className="w-3 h-3" aria-hidden="true" />{s.label}
    </span>
  )
}

export function dateRange(a: Pick<Achievement, 'start_date' | 'end_date'>): string | null {
  if (!a.start_date && !a.end_date) return null
  if (a.start_date && a.end_date) return `${formatDate(a.start_date)} – ${formatDate(a.end_date)}`
  return formatDate((a.start_date || a.end_date) as string)
}

export default function Achievements() {
  const toast = useToast()
  const confirm = useConfirm()
  const [items, setItems] = useState<Achievement[] | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<Achievement | 'new' | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  // ?add=competition&title=...&organisation=...&url=... opens "Add" filled in -
  // how the Competitions page hands over a contest the student took part in.
  const [params, setParams] = useSearchParams()
  const [prefill, setPrefill] = useState<Partial<Draft> | null>(null)
  useEffect(() => {
    const kind = params.get('add') as AchievementKind | null
    if (!kind || !(['project', 'internship', 'certification', 'competition', 'publication'] as string[]).includes(kind)) return
    setPrefill({ kind, title: params.get('title') ?? '', organisation: params.get('organisation') ?? '', url: params.get('url') ?? '' })
    setEditing('new')
    setParams({}, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  // Verification is done by a college's staff; a student with no college keeps
  // their entries as their own.
  const canVerify = !!useAuthStore((s) => s.user?.college_id)

  const load = useCallback(() => {
    api.get<{ items: Achievement[] }>('/portal/me/achievements')
      .then((r) => setItems(r.data.items))
      .catch((e) => setError(apiError(e, 'Could not load your achievements.')))
  }, [])
  useEffect(load, [load])

  const submit = async (a: Achievement) => {
    setBusy(a.id)
    try {
      await api.post(`/portal/me/achievements/${a.id}/submit`)
      toast.success('Sent to your department for verification')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not send it for verification.'))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (a: Achievement) => {
    if (!(await confirm({
      title: `Remove “${a.title}”?`,
      message: a.status === 'verified'
        ? 'It is verified. Removing it takes it off your passport, and adding it again means getting it checked again.'
        : 'It comes off your profile and your passport.',
      confirmLabel: 'Remove',
      tone: 'danger',
    }))) return
    setBusy(a.id)
    try {
      await api.delete(`/portal/me/achievements/${a.id}`)
      toast.success('Removed')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not remove it.'))
    } finally {
      setBusy(null)
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!items) return <div className="text-sm text-gray-400">Loading…</div>

  const verified = items.filter((i) => i.status === 'verified').length
  const pending = items.filter((i) => i.status === 'pending').length

  return (
    <div className="space-y-5 max-w-4xl">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Achievements</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-2xl">
            {canVerify
              ? 'Projects, internships, certifications and competitions. Add a link someone can open, then send it for verification. Recruiters see which ones your college has checked.'
              : 'Projects, internships, certifications and competitions. Add a link someone can open — a repository or certificate is what makes an entry convincing on your passport.'}
          </p>
        </div>
        <button onClick={() => setEditing('new')} className={primaryBtn}><Plus className="w-4 h-4" />Add</button>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <Count label="On your profile" value={items.length} />
        <Count label="Verified" value={verified} tone="text-green-700" />
        <Count label="Waiting for review" value={pending} tone="text-amber-700" />
      </div>

      <GitHubCard onProjectAdded={load} />

      {items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <FolderGit2 className="w-8 h-8 text-gray-300 mx-auto mb-2" />
          <p className="text-sm text-gray-600 font-medium">Nothing here yet</p>
          <p className="text-sm text-gray-400 mt-1">Start with your best project and a GitHub link.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((a) => (
            <AchievementCard key={a.id} a={a} busy={busy === a.id} canVerify={canVerify}
              onEdit={() => setEditing(a)} onSubmit={() => submit(a)} onRemove={() => remove(a)} />
          ))}
        </ul>
      )}

      {editing && (
        <AchievementModal initial={editing === 'new' ? null : editing} prefill={editing === 'new' ? prefill : null}
          canVerify={canVerify} onClose={() => { setEditing(null); setPrefill(null) }}
          onSaved={() => { setEditing(null); setPrefill(null); load() }} />
      )}
    </div>
  )
}

function Count({ label, value, tone = 'text-gray-900' }: { label: string; value: number; tone?: string }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={cn('text-2xl font-bold', tone)}>{value}</p>
    </div>
  )
}

function AchievementCard({ a, busy, canVerify, onEdit, onSubmit, onRemove }: {
  a: Achievement; busy: boolean; canVerify: boolean; onEdit: () => void; onSubmit: () => void; onRemove: () => void
}) {
  const kind = KINDS[a.kind]
  const Icon = kind.icon
  const when = dateRange(a)
  return (
    <li className="bg-white rounded-xl border border-gray-200 p-4">
      <div className="flex items-start gap-3">
        <div className="w-9 h-9 rounded-lg bg-primary-50 text-primary-600 flex items-center justify-center shrink-0">
          <Icon className="w-4 h-4" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold text-gray-900 break-words">{a.title}</h2>
            <StatusTag status={a.status} />
            {a.source === 'officer' && (
              <span className="inline-flex items-center gap-1 text-[11px] text-blue-700">
                <Building2 className="w-3 h-3" aria-hidden="true" />Added by the placement office
              </span>
            )}
          </div>
          <p className="text-xs text-gray-500 mt-0.5">
            {kind.label}{a.organisation && ` · ${a.organisation}`}{when && ` · ${when}`}
          </p>
          {a.description && <p className="text-sm text-gray-600 mt-2 whitespace-pre-line">{a.description}</p>}
          {a.skills.length > 0 && (
            <ul className="flex flex-wrap gap-1.5 mt-2">
              {a.skills.map((s) => <li key={s} className="px-2 py-0.5 rounded-full bg-gray-100 text-xs text-gray-600">{s}</li>)}
            </ul>
          )}
          {a.url && (
            <a href={a.url} target="_blank" rel="noopener noreferrer"
              className="inline-flex items-center gap-1 mt-2 text-sm text-primary-600 hover:underline break-all">
              <ExternalLink className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />{a.url}
            </a>
          )}
          {a.status === 'verified' && a.reviewer_name && (
            <p className="text-xs text-green-700 mt-2">
              Verified by {a.reviewer_name}{a.reviewed_at && ` on ${formatDate(a.reviewed_at)}`}
              {a.review_note && ` — “${a.review_note}”`}
            </p>
          )}
          {a.status === 'rejected' && a.review_note && (
            <p className="text-xs text-red-700 mt-2 bg-red-50 rounded px-2 py-1.5">
              Not accepted{a.reviewer_name && ` by ${a.reviewer_name}`}: {a.review_note}. Fix it and send it again.
            </p>
          )}
          {a.status === 'unreviewed' && !a.url && a.editable && (
            <p className="text-xs text-gray-400 mt-2">Add a link (a repository, certificate or letter) so it can be checked.</p>
          )}
        </div>
      </div>
      {a.editable && (
        <div className="flex flex-wrap justify-end gap-2 mt-3">
          <button onClick={onRemove} disabled={busy} className={ghostBtn}><Trash2 className="w-3.5 h-3.5" />Remove</button>
          <button onClick={onEdit} disabled={busy} className={ghostBtn}><Pencil className="w-3.5 h-3.5" />Edit</button>
          {canVerify && (a.status === 'unreviewed' || a.status === 'rejected') && (
            <button onClick={onSubmit} disabled={busy} className={primaryBtn}>
              <Send className="w-3.5 h-3.5" />Send for verification
            </button>
          )}
        </div>
      )}
    </li>
  )
}

interface Draft {
  kind: AchievementKind
  title: string
  organisation: string
  description: string
  skills: string
  url: string
  start_date: string
  end_date: string
}

function toDraft(a: Achievement | null): Draft {
  return {
    kind: a?.kind ?? 'project',
    title: a?.title ?? '',
    organisation: a?.organisation ?? '',
    description: a?.description ?? '',
    skills: (a?.skills ?? []).join(', '),
    url: a?.url ?? '',
    start_date: a?.start_date ?? '',
    end_date: a?.end_date ?? '',
  }
}

function AchievementModal({ initial, prefill, canVerify, onClose, onSaved }: {
  initial: Achievement | null; prefill?: Partial<Draft> | null; canVerify: boolean; onClose: () => void; onSaved: () => void
}) {
  const toast = useToast()
  const [form, setForm] = useState<Draft>(() => ({ ...toDraft(initial), ...(prefill ?? {}) }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const start = { ...toDraft(initial), ...(prefill ?? {}) }
  const dirty = (Object.keys(form) as (keyof Draft)[]).some((k) => form[k] !== start[k])
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => { setForm((f) => ({ ...f, [k]: v })); setError('') }
  const reviewed = initial && (initial.status === 'verified' || initial.status === 'rejected')

  const save = async (e: React.FormEvent, submit: boolean) => {
    e.preventDefault()
    if (form.title.trim().length < 2) { setError('Give it a title.'); return }
    if (form.url && !/^https?:\/\//i.test(form.url.trim())) { setError('The link must start with http:// or https://'); return }
    if (form.start_date && form.end_date && form.end_date < form.start_date) { setError('The end date is before the start date.'); return }
    const body = {
      kind: form.kind,
      title: form.title.trim(),
      organisation: form.organisation.trim() || null,
      description: form.description.trim() || null,
      skills: form.skills.split(',').map((s) => s.trim()).filter(Boolean),
      url: form.url.trim() || null,
      start_date: form.start_date || null,
      end_date: form.end_date || null,
    }
    setBusy(true)
    try {
      if (initial) await api.put(`/portal/me/achievements/${initial.id}`, body)
      else await api.post('/portal/me/achievements', { ...body, submit })
      toast.success(submit ? 'Saved and sent for verification' : 'Saved')
      onSaved()
    } catch (err) {
      setError(apiError(err, 'Could not save it.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={dirty} panelClassName="w-full max-w-lg max-h-[90vh] overflow-y-auto">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>{initial ? 'Edit achievement' : 'Add an achievement'}</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={(e) => save(e, false)} noValidate className="p-6 space-y-4">
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Type</span>
          <select value={form.kind} onChange={(e) => set('kind', e.target.value as AchievementKind)} className={inputClass}>
            {(Object.keys(KINDS) as AchievementKind[]).map((k) => <option key={k} value={k}>{KINDS[k].label}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Title *</span>
          <input value={form.title} onChange={(e) => set('title', e.target.value)} maxLength={200} className={inputClass}
            placeholder={form.kind === 'internship' ? 'Software intern' : 'Library management app'} />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">{KINDS[form.kind].org}</span>
          <input value={form.organisation} onChange={(e) => set('organisation', e.target.value)} maxLength={200} className={inputClass} />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">What you did</span>
          <textarea value={form.description} onChange={(e) => set('description', e.target.value)} rows={3} maxLength={2000}
            className={inputClass} placeholder="One or two lines: the problem, what you built, the result." />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Skills used, separated by commas</span>
          <input value={form.skills} onChange={(e) => set('skills', e.target.value)} className={inputClass} placeholder="React, FastAPI, PostgreSQL" />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Link a reviewer can open</span>
          <input value={form.url} onChange={(e) => set('url', e.target.value)} maxLength={500} inputMode="url" className={inputClass}
            placeholder="https://github.com/you/project" />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">From</span>
            <input type="date" value={form.start_date} onChange={(e) => set('start_date', e.target.value)} className={inputClass} />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">To</span>
            <input type="date" value={form.end_date} onChange={(e) => set('end_date', e.target.value)} className={inputClass} />
          </label>
        </div>
        {reviewed && dirty && (
          <p className="text-xs text-amber-700 bg-amber-50 rounded px-2 py-1.5">
            This has been reviewed. Changing it removes the review, and you will need to send it for verification again.
          </p>
        )}
        {error && <ErrorNote text={error} />}
        <div className="flex flex-wrap justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={ghostBtn}>{busy ? 'Saving…' : 'Save'}</button>
          {!initial && canVerify && (
            <button type="button" disabled={busy} onClick={(e) => save(e, true)} className={primaryBtn}>
              <Send className="w-4 h-4" />Save and send for verification
            </button>
          )}
        </div>
      </form>
    </Modal>
  )
}
