import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, ExternalLink, Inbox, X } from 'lucide-react'
import api from '@/lib/api'
import type { AchievementForReview, AchievementStatus } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { KINDS, StatusTag, dateRange } from '@/pages/portal/Achievements'
import { apiError } from '@/pages/portal/coach-ui'

/**
 * Where faculty and officers check what students have claimed. Oldest request
 * first. A verification is what the passport and recruiter view show as
 * "Verified", so the page puts the link to open front and centre: verify only
 * what you have actually looked at.
 */

const TABS: { key: AchievementStatus | 'all'; label: string }[] = [
  { key: 'pending', label: 'Waiting' },
  { key: 'verified', label: 'Verified' },
  { key: 'rejected', label: 'Not accepted' },
  { key: 'all', label: 'All' },
]

export default function EvidenceQueue() {
  const toast = useToast()
  const [tab, setTab] = useState<AchievementStatus | 'all'>('pending')
  const [items, setItems] = useState<AchievementForReview[] | null>(null)
  const [pending, setPending] = useState(0)
  const [busy, setBusy] = useState<number | null>(null)
  const [rejecting, setRejecting] = useState<AchievementForReview | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    setItems(null)
    setError('')
    api.get<{ items: AchievementForReview[]; pending: number }>('/achievements', { params: { status: tab } })
      .then((r) => { setItems(r.data.items); setPending(r.data.pending) })
      .catch((e) => { setItems([]); setError(apiError(e, 'Could not load the queue.')) })
  }, [tab])
  useEffect(load, [load])

  const review = async (a: AchievementForReview, decision: 'verify' | 'reject', note?: string) => {
    setBusy(a.id)
    try {
      await api.post(`/achievements/${a.id}/review`, { decision, note: note || null })
      toast.success(decision === 'verify' ? `Verified for ${a.student.name ?? 'the student'}` : 'Sent back to the student')
      setRejecting(null)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not save the review.'))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500 max-w-3xl">
        Students' projects, internships and certifications waiting to be checked. Open the link before
        verifying — a verified item is shown to recruiters as checked by the college.
      </p>

      <div role="tablist" className="flex flex-wrap gap-1 border-b border-gray-200">
        {TABS.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={cn('px-3 py-2 text-sm font-medium border-b-2 -mb-px',
              tab === t.key ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {t.label}{t.key === 'pending' && pending > 0 && (
              <span className="ml-1.5 px-1.5 rounded-full bg-amber-100 text-amber-800 text-xs">{pending}</span>
            )}
          </button>
        ))}
      </div>

      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

      {!items ? (
        <p className="text-sm text-gray-400 py-8 text-center">Loading…</p>
      ) : items.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <Inbox className="w-8 h-8 mx-auto mb-2" />
          <p className="text-sm">{tab === 'pending' ? 'Nothing waiting. All caught up.' : 'Nothing here.'}</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((a) => {
            const kind = KINDS[a.kind]
            const Icon = kind.icon
            const when = dateRange(a)
            return (
              <li key={a.id} className="bg-white rounded-xl border border-gray-200 p-4">
                <div className="flex flex-col sm:flex-row sm:items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-xs text-gray-500">
                      <span className="font-medium text-gray-700">{a.student.name}</span>
                      {' · '}{a.student.roll_number} · {a.student.branch} · Batch {a.student.batch_year}
                    </p>
                    <div className="flex flex-wrap items-center gap-2 mt-1">
                      <Icon className="w-4 h-4 text-primary-600" aria-hidden="true" />
                      <h2 className="font-semibold text-gray-900 break-words">{a.title}</h2>
                      <StatusTag status={a.status} />
                    </div>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {kind.label}{a.organisation && ` · ${a.organisation}`}{when && ` · ${when}`}
                      {a.submitted_at && ` · sent ${formatDate(a.submitted_at)}`}
                    </p>
                    {a.description && <p className="text-sm text-gray-600 mt-2 whitespace-pre-line">{a.description}</p>}
                    {a.skills.length > 0 && <p className="text-xs text-gray-500 mt-1">Skills: {a.skills.join(', ')}</p>}
                    {a.url ? (
                      <a href={a.url} target="_blank" rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 mt-2 text-sm text-primary-600 hover:underline break-all">
                        <ExternalLink className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />{a.url}
                      </a>
                    ) : (
                      <p className="text-xs text-amber-700 mt-2">No link given. Ask the student for evidence, or check it another way.</p>
                    )}
                    {a.reviewer_name && a.status !== 'pending' && (
                      <p className="text-xs text-gray-500 mt-2">
                        {a.status === 'verified' ? 'Verified' : 'Not accepted'} by {a.reviewer_name}
                        {a.reviewed_at && ` on ${formatDate(a.reviewed_at)}`}{a.review_note && ` — “${a.review_note}”`}
                      </p>
                    )}
                  </div>
                  {a.status !== 'verified' && (
                    <div className="flex gap-2 sm:flex-col sm:items-stretch shrink-0">
                      <button onClick={() => review(a, 'verify')} disabled={busy === a.id} className={primaryBtn}>
                        <BadgeCheck className="w-4 h-4" />Verify
                      </button>
                      {a.status !== 'rejected' && (
                        <button onClick={() => setRejecting(a)} disabled={busy === a.id} className={ghostBtn}>
                          <X className="w-4 h-4" />Not accepted
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {rejecting && (
        <RejectModal item={rejecting} busy={busy === rejecting.id} onClose={() => setRejecting(null)}
          onReject={(note) => review(rejecting, 'reject', note)} />
      )}
    </div>
  )
}

function RejectModal({ item, busy, onClose, onReject }: {
  item: AchievementForReview; busy: boolean; onClose: () => void; onReject: (note: string) => void
}) {
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  return (
    <Modal onClose={onClose} isDirty={!!note.trim()} panelClassName="w-full max-w-md">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>Send “{item.title}” back</ModalTitle>
        <ModalClose />
      </div>
      <form className="p-6 space-y-4" noValidate onSubmit={(e) => {
        e.preventDefault()
        if (!note.trim()) { setError('Say what is missing, so the student can fix it.'); return }
        onReject(note.trim())
      }}>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">What does {item.student.name ?? 'the student'} need to fix? *</span>
          <textarea value={note} onChange={(e) => { setNote(e.target.value); setError('') }} rows={3} maxLength={1000}
            className={inputClass} placeholder="e.g. The repository is empty — push the code and send it again." />
        </label>
        {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Saving…' : 'Send back'}</button>
        </div>
      </form>
    </Modal>
  )
}
