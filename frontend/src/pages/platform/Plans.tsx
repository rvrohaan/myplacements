import { useCallback, useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import api from '@/lib/api'
import type { PlanGrantRow } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { Modal, ModalCancelButton, ModalClose, ModalTitle } from '@/components/ui/modal'
import { inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'

/**
 * Who is on Premium or Gold, and why. Until payments exist, a grant from here
 * is the only way off Free - to a whole college, or to one student.
 */

interface CollegeOption { id: number; name: string }

const PLAN_BADGE = {
  premium: 'bg-blue-50 text-blue-700 border-blue-200',
  gold: 'bg-amber-50 text-amber-800 border-amber-200',
  free: 'bg-gray-50 text-gray-600 border-gray-200',
} as const

export default function Plans() {
  const toast = useToast()
  const confirm = useConfirm()
  const [grants, setGrants] = useState<PlanGrantRow[] | null>(null)
  const [ended, setEnded] = useState(false)
  const [colleges, setColleges] = useState<CollegeOption[]>([])
  const [adding, setAdding] = useState(false)

  const load = useCallback(() => {
    api.get<PlanGrantRow[]>('/entitlements/grants', { params: { include_ended: ended } })
      .then((r) => setGrants(r.data)).catch(() => setGrants([]))
  }, [ended])
  useEffect(load, [load])
  useEffect(() => {
    api.get<CollegeOption[]>('/colleges').then((r) => setColleges(r.data)).catch(() => setColleges([]))
  }, [])

  const revoke = async (g: PlanGrantRow) => {
    const who = g.student ? `${g.student.name ?? g.student.roll_number}` : g.college?.name
    if (!(await confirm({
      title: `End ${g.plan} for ${who}?`,
      message: 'It ends today. Their allowances fall back to their next plan (often Free) straight away.',
      confirmLabel: 'End plan', tone: 'danger',
    }))) return
    try {
      await api.delete(`/entitlements/grants/${g.id}`)
      toast.success('Plan ended')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not end the plan.'))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-2xl">
          Students are on Free unless a grant here says otherwise. A college grant covers every student of that college;
          a personal grant covers one student. Where both apply, the better plan wins.
        </p>
        <button onClick={() => setAdding(true)} className={primaryBtn}><Plus className="w-4 h-4" />Grant a plan</button>
      </div>

      <label className="inline-flex items-center gap-2 text-sm text-gray-600">
        <input type="checkbox" checked={ended} onChange={(e) => setEnded(e.target.checked)} />
        Show ended and revoked grants
      </label>

      {!grants ? <p className="text-sm text-gray-400">Loading…</p> : grants.length === 0 ? (
        <p className="text-sm text-gray-400 bg-white rounded-xl border border-dashed border-gray-300 p-6 text-center">
          No plans granted. Every student is on Free.
        </p>
      ) : (
        <div className="overflow-x-auto bg-white rounded-xl border border-gray-200">
          <table className="w-full text-sm min-w-[640px]">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b border-gray-100">
                <th className="font-medium px-4 py-2">Plan</th>
                <th className="font-medium px-4 py-2">For</th>
                <th className="font-medium px-4 py-2">From</th>
                <th className="font-medium px-4 py-2">Until</th>
                <th className="font-medium px-4 py-2">Note</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {grants.map((g) => (
                <tr key={g.id} className={cn('border-t border-gray-100', !g.active && 'text-gray-400')}>
                  <td className="px-4 py-2">
                    <span className={cn('px-1.5 py-0.5 rounded border text-[11px] font-semibold capitalize', PLAN_BADGE[g.plan])}>{g.plan}</span>
                    {!g.active && <span className="ml-1.5 text-[11px]">{g.revoked_at ? 'revoked' : 'ended'}</span>}
                  </td>
                  <td className="px-4 py-2">
                    {g.student
                      ? <>{g.student.name ?? 'Student'} <span className="text-xs text-gray-500">· {g.student.roll_number}{g.college && ` · ${g.college.name}`}</span></>
                      : g.company
                        ? <>{g.company.name} <span className="text-xs text-gray-500">· recruiter company</span></>
                        : <>{g.college?.name} <span className="text-xs text-gray-500">· all students</span></>}
                  </td>
                  <td className="px-4 py-2 tabular-nums">{formatDate(g.starts_on)}</td>
                  <td className="px-4 py-2 tabular-nums">{g.ends_on ? formatDate(g.ends_on) : 'Until revoked'}</td>
                  <td className="px-4 py-2 text-xs text-gray-500 max-w-[16rem] truncate" title={g.note ?? ''}>{g.note}</td>
                  <td className="px-4 py-2 text-right">
                    {g.active && (
                      <button onClick={() => revoke(g)} className="text-xs font-medium text-red-600 hover:underline">End</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {adding && <GrantModal colleges={colleges} onClose={() => setAdding(false)} onDone={() => { setAdding(false); load() }} />}
    </div>
  )
}

function GrantModal({ colleges, onClose, onDone }: { colleges: CollegeOption[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [plan, setPlan] = useState<'premium' | 'gold'>('premium')
  const [collegeId, setCollegeId] = useState('')
  const [scope, setScope] = useState<'college' | 'student'>('college')
  const [roll, setRoll] = useState('')
  const [months, setMonths] = useState('12')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!collegeId) { setError('Choose a college.'); return }
    if (scope === 'student' && !roll.trim()) { setError('Enter the student’s roll number.'); return }
    setBusy(true)
    setError('')
    try {
      await api.post('/entitlements/grants', {
        plan, college_id: Number(collegeId),
        roll_number: scope === 'student' ? roll.trim() : undefined,
        months: months === 'open' ? undefined : Number(months),
        note: note.trim() || undefined,
      })
      toast.success(`${plan === 'gold' ? 'Gold' : 'Premium'} granted`)
      onDone()
    } catch (err) {
      setError(apiError(err, 'Could not grant the plan.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal onClose={onClose} isDirty={!!(collegeId || roll || note)} panelClassName="w-full max-w-md">
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
        <ModalTitle>Grant a plan</ModalTitle>
        <ModalClose />
      </div>
      <form onSubmit={submit} noValidate className="p-6 space-y-4">
        <div role="radiogroup" aria-label="Plan" className="grid grid-cols-2 gap-2">
          {(['premium', 'gold'] as const).map((p) => (
            <button key={p} type="button" role="radio" aria-checked={plan === p} onClick={() => setPlan(p)}
              className={cn('px-3 py-2 rounded-lg border text-sm font-medium capitalize',
                plan === p ? 'border-primary-500 bg-primary-50 text-primary-700' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
              {p}
            </button>
          ))}
        </div>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">College *</span>
          <select value={collegeId} onChange={(e) => { setCollegeId(e.target.value); setError('') }} className={inputClass}>
            <option value="">Choose a college</option>
            {colleges.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <div role="radiogroup" aria-label="Who" className="flex gap-4 text-sm">
          {(['college', 'student'] as const).map((s) => (
            <label key={s} className="inline-flex items-center gap-1.5">
              <input type="radio" checked={scope === s} onChange={() => setScope(s)} />
              {s === 'college' ? 'Every student of the college' : 'One student'}
            </label>
          ))}
        </div>
        {scope === 'student' && (
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Roll number *</span>
            <input value={roll} onChange={(e) => { setRoll(e.target.value); setError('') }} className={inputClass} placeholder="CS26014" />
          </label>
        )}
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">For</span>
          <select value={months} onChange={(e) => setMonths(e.target.value)} className={inputClass}>
            {['1', '3', '6', '12', '24'].map((m) => <option key={m} value={m}>{m} month{m === '1' ? '' : 's'}</option>)}
            <option value="open">Until I end it</option>
          </select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Note</span>
          <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} className={inputClass}
            placeholder="e.g. Pilot, Nov 2026 – invoice #12" />
        </label>
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <ModalCancelButton />
          <button type="submit" disabled={busy} className={primaryBtn}>{busy ? 'Granting…' : 'Grant'}</button>
        </div>
      </form>
    </Modal>
  )
}
