import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Ban, ExternalLink } from 'lucide-react'
import api from '@/lib/api'
import type { EmployerOrgRow, OrgStatus } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'

/**
 * Companies on the open recruiter portal. Nobody there sees a student until
 * their company is approved here - so check the domain is a real employer and
 * the people signing up plausibly hire for it.
 */

const STATUS: Record<OrgStatus, { label: string; className: string }> = {
  pending: { label: 'Awaiting review', className: 'bg-amber-50 text-amber-800 border-amber-200' },
  approved: { label: 'Approved', className: 'bg-green-50 text-green-700 border-green-200' },
  rejected: { label: 'Rejected', className: 'bg-red-50 text-red-700 border-red-200' },
  suspended: { label: 'Suspended', className: 'bg-gray-100 text-gray-700 border-gray-300' },
}
const FILTERS: (OrgStatus | '')[] = ['pending', 'approved', '', 'rejected', 'suspended']

export default function Employers() {
  const toast = useToast()
  const [filter, setFilter] = useState<OrgStatus | ''>('pending')
  const [rows, setRows] = useState<EmployerOrgRow[] | null>(null)
  const [refusing, setRefusing] = useState<{ org: EmployerOrgRow; status: 'rejected' | 'suspended' } | null>(null)

  const load = useCallback(() => {
    api.get<EmployerOrgRow[]>('/hiring/orgs', { params: { status: filter || undefined } })
      .then((r) => setRows(r.data)).catch(() => setRows([]))
  }, [filter])
  useEffect(load, [load])

  const review = async (org: EmployerOrgRow, status: OrgStatus, note?: string) => {
    try {
      await api.post(`/hiring/orgs/${org.id}/review`, { status, note: note || null })
      toast.success(status === 'approved' ? `${org.name} approved; we've emailed their team` : `${org.name}: ${STATUS[status].label.toLowerCase()}`)
      setRefusing(null)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not save the review.'))
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500 max-w-3xl">
        Employers sign up at <span className="font-mono text-gray-700">recruiters.</span> with a work email; everyone from the same
        domain shares one company account. Approve a company before it can search the students who chose to be found.
      </p>
      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter by status">
        {FILTERS.map((f) => (
          <button key={f || 'all'} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
            className={cn('px-3 py-1 rounded-full text-sm border', filter === f ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-200 hover:bg-gray-50')}>
            {f ? STATUS[f].label : 'All'}
          </button>
        ))}
      </div>

      {!rows ? <p className="text-sm text-gray-400">Loading…</p> : rows.length === 0 ? (
        <p className="text-sm text-gray-400 bg-white rounded-xl border border-dashed border-gray-300 p-6 text-center">No companies here.</p>
      ) : (
        <ul className="space-y-3">
          {rows.map((o) => (
            <li key={o.id} className="bg-white rounded-xl border border-gray-200 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-semibold text-gray-900 flex items-center gap-2">
                    {o.name}
                    <span className={cn('px-1.5 py-0.5 rounded border text-[11px] font-medium', STATUS[o.status].className)}>{STATUS[o.status].label}</span>
                  </p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    @{o.email_domain}
                    {o.website && <> · <a href={o.website} target="_blank" rel="noreferrer noopener" className="text-primary-600 hover:underline inline-flex items-center gap-0.5">{o.website.replace(/^https?:\/\//, '')}<ExternalLink className="w-3 h-3" /></a></>}
                    {' '}· signed up {formatDate(o.created_at)} · {o.profiles_opened} profiles opened · {o.plan} plan
                  </p>
                  {o.review_note && <p className="text-xs text-gray-600 mt-1">Note: {o.review_note}</p>}
                </div>
                <div className="flex gap-2">
                  {o.status !== 'approved' && (
                    <button onClick={() => review(o, 'approved')} className={primaryBtn}><BadgeCheck className="w-4 h-4" />Approve</button>
                  )}
                  {o.status === 'pending' && (
                    <button onClick={() => setRefusing({ org: o, status: 'rejected' })}
                      className="px-3 py-2 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50">Reject</button>
                  )}
                  {o.status === 'approved' && (
                    <button onClick={() => setRefusing({ org: o, status: 'suspended' })}
                      className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border border-red-200 text-red-700 hover:bg-red-50"><Ban className="w-4 h-4" />Suspend</button>
                  )}
                </div>
              </div>
              <ul className="mt-3 text-sm divide-y divide-gray-100 border-t border-gray-100">
                {o.people.map((p) => (
                  <li key={p.email} className="py-1.5 flex flex-wrap justify-between gap-2">
                    <span className="text-gray-800">{p.name}{p.job_title && <span className="text-gray-500"> · {p.job_title}</span>}</span>
                    <span className="text-xs text-gray-500">{p.email}{!p.confirmed && ' · email not confirmed'}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {refusing && <RefuseModal org={refusing.org} status={refusing.status} onClose={() => setRefusing(null)} onSave={(note) => review(refusing.org, refusing.status, note)} />}
    </div>
  )
}

function RefuseModal({ org, status, onClose, onSave }: {
  org: EmployerOrgRow; status: 'rejected' | 'suspended'; onClose: () => void; onSave: (note: string) => void
}) {
  const [note, setNote] = useState('')
  const verb = status === 'rejected' ? 'Reject' : 'Suspend'
  return (
    <Modal onClose={onClose} isDirty={!!note} panelClassName="w-full max-w-md">
      <div className="p-5 space-y-3">
        <div className="flex items-start justify-between gap-3">
          <ModalTitle>{verb} {org.name}?</ModalTitle>
          <ModalClose />
        </div>
        <label className="block">
          <span className="block text-sm font-medium text-gray-700 mb-1">Why? Their team sees this.</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={1000} className={inputClass}
            placeholder={status === 'rejected' ? 'e.g. We couldn’t confirm this is a hiring company.' : 'e.g. Reported for contacting students about unrelated offers.'} />
        </label>
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button disabled={note.trim().length < 3} onClick={() => onSave(note.trim())}
            className="px-4 py-2 rounded-lg text-sm font-medium bg-red-600 text-white hover:bg-red-700 disabled:opacity-50">{verb}</button>
        </div>
      </div>
    </Modal>
  )
}
