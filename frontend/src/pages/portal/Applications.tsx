import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ListChecks, BookOpen, LifeBuoy, Check, X, Minus, IndianRupee, Scale, Star } from 'lucide-react'
import api from '@/lib/api'
import type { ApplicationsView, StudentApplication, StudentOffer } from '@/types'
import { cn, formatDate, formatCTC } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote, Thinking } from './coach-ui'

export default function Applications() {
  const toast = useToast()
  const navigate = useNavigate()
  const [data, setData] = useState<ApplicationsView | null>(null)
  const [eligible, setEligible] = useState<number | null>(null)
  const [offers, setOffers] = useState<{ expected_ctc?: number | null; offers: StudentOffer[] } | null>(null)
  const [recovering, setRecovering] = useState<number | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<ApplicationsView>('/portal/me/applications').then((r) => setData(r.data)).catch(() => setError('Could not load your applications.'))
    api.get('/portal/me/offers').then((r) => setOffers(r.data)).catch(() => {})
    api.get('/portal/me/drives').then((r) => setEligible(r.data.filter((d: { applied: boolean }) => !d.applied).length)).catch(() => {})
  }, [])

  const recover = async (app: StudentApplication) => {
    // Always POST: for an existing plan it is free and re-activates it if archived.
    setRecovering(app.id)
    try {
      await api.post(`/portal/me/applications/${app.id}/recovery`)
      if (!app.recovery_plan_id) toast.success('Your recovery plan is ready')
      navigate('/portal/plan')
    } catch (err) {
      toast.error(apiError(err, 'Could not build a recovery plan.'))
    } finally {
      setRecovering(null)
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!data) return <div className="text-center py-20 text-gray-400">Loading...</div>

  const funnel = [{ label: 'Eligible', count: eligible, to: '/portal/drives' }, ...data.stages.map((s) => ({ label: s, count: data.counts[s] ?? 0, to: '' }))]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <ListChecks className="w-6 h-6 text-primary-600" /> My Applications
        </h1>
        <p className="text-sm text-gray-500">Every application from applied to offer, and what to do when one doesn't work out.</p>
      </div>

      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
        {funnel.map((f) => {
          const body = (
            <>
              <p className="text-xl font-bold text-gray-900">{f.count ?? '—'}</p>
              <p className="text-[11px] text-gray-500">{f.label}</p>
            </>
          )
          return f.to ? (
            <Link key={f.label} to={f.to} className="bg-primary-50 border border-primary-200 rounded-xl p-3 text-center hover:bg-primary-100">{body}</Link>
          ) : (
            <div key={f.label} className="bg-white border border-gray-200 rounded-xl p-3 text-center">{body}</div>
          )
        })}
      </div>

      {offers && offers.offers.length > 0 && <OfferComparison offers={offers.offers} expected={offers.expected_ctc} />}

      {data.applications.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-400">
          You haven't applied to any drives yet. <Link to="/portal/drives" className="text-primary-600 hover:underline">Browse eligible drives →</Link>
        </div>
      ) : (
        <div className="space-y-3">
          {data.applications.map((a) => (
            <ApplicationCard key={a.id} app={a} stages={data.stages} recovering={recovering === a.id} onRecover={() => recover(a)} />
          ))}
        </div>
      )}
      {recovering != null && <Thinking text="Working out what went wrong and planning your next 7 days..." />}
    </div>
  )
}

const OUTCOME_STYLES: Record<StudentApplication['outcome'], string> = {
  active: 'bg-blue-50 text-blue-700',
  selected: 'bg-green-50 text-green-700',
  rejected: 'bg-rose-50 text-rose-700',
  withdrawn: 'bg-gray-100 text-gray-600',
}

function ApplicationCard({ app, stages, recovering, onRecover }: { app: StudentApplication; stages: string[]; recovering: boolean; onRecover: () => void }) {
  const stopped = app.outcome === 'rejected' || app.outcome === 'withdrawn'
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-4">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <p className="font-semibold text-gray-900">{app.job_role}</p>
          <p className="text-xs text-gray-500">
            {app.company_name} · applied {formatDate(app.registered_at)}{app.drive_date && ` · drive ${formatDate(app.drive_date)}`}
          </p>
        </div>
        <span className={cn('px-2 py-0.5 rounded-full text-xs font-medium capitalize', OUTCOME_STYLES[app.outcome])}>
          {app.outcome === 'active' ? app.stage : app.outcome === 'selected' ? 'Offer' : app.outcome}
        </span>
      </div>

      {/* Pipeline */}
      <ol className="flex items-center">
        {stages.map((s, i) => {
          const reached = i <= app.stage_index
          const failedHere = stopped && i === app.stage_index
          return (
            <li key={s} className="flex-1 flex items-center last:flex-none">
              <div className="flex flex-col items-center gap-1">
                <span className={cn('w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-semibold',
                  failedHere ? 'bg-rose-500 text-white'
                    : reached ? (app.outcome === 'selected' && i === stages.length - 1 ? 'bg-green-500 text-white' : 'bg-primary-600 text-white')
                    : 'bg-gray-100 text-gray-400')}>
                  {failedHere ? <X className="w-3.5 h-3.5" /> : reached ? <Check className="w-3.5 h-3.5" /> : i + 1}
                </span>
                <span className={cn('text-[10px] sm:text-[11px] whitespace-nowrap', reached ? 'text-gray-700' : 'text-gray-400')}>{s}</span>
              </div>
              {i < stages.length - 1 && (
                <span className={cn('flex-1 h-0.5 mx-1 mb-4', i < app.stage_index ? 'bg-primary-400' : 'bg-gray-200')} />
              )}
            </li>
          )
        })}
      </ol>

      {app.rounds.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {app.rounds.map((r) => (
            <span key={r.name} className={cn('flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px]',
              r.passed === true ? 'bg-green-50 text-green-700' : r.passed === false ? 'bg-rose-50 text-rose-700' : 'bg-gray-100 text-gray-500')}>
              {r.passed === true ? <Check className="w-3 h-3" /> : r.passed === false ? <X className="w-3 h-3" /> : <Minus className="w-3 h-3" />}
              {r.name}
            </span>
          ))}
        </div>
      )}

      {app.offer && (
        <p className="flex items-center gap-1.5 text-sm text-green-700">
          <IndianRupee className="w-4 h-4" /> Offer{app.offer.ctc != null && `: ${formatCTC(app.offer.ctc)}`} · {app.offer.status}
        </p>
      )}
      {app.outcome === 'rejected' && app.rejection_reason && (
        <p className="text-sm text-gray-600"><span className="font-medium">Feedback recorded:</span> {app.rejection_reason}</p>
      )}

      <div className="flex flex-wrap gap-2">
        {app.outcome === 'active' && (
          <Link to={`/portal/drives/${app.drive_id}/kit`} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-primary-200 text-primary-700 hover:bg-primary-50 text-sm font-medium">
            <BookOpen className="w-4 h-4" /> Prep kit
          </Link>
        )}
        {app.outcome === 'rejected' && (
          <button onClick={onRecover} disabled={recovering} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-sm font-medium disabled:opacity-60">
            <LifeBuoy className="w-4 h-4" />
            {app.recovery_plan_id ? 'Open my recovery plan' : recovering ? 'Building...' : 'Bounce back: get a recovery plan'}
          </button>
        )}
      </div>
    </div>
  )
}

function Check3({ value }: { value: boolean | null }) {
  if (value == null) return <span className="text-gray-300">—</span>
  return value ? <Check className="w-4 h-4 text-green-600 mx-auto" /> : <X className="w-4 h-4 text-gray-400 mx-auto" />
}

/** Offers side by side. Facts only: which one to take is the student's call,
 *  so nothing here is ranked or labelled "best" beyond the plain highest CTC. */
function OfferComparison({ offers, expected }: { offers: StudentOffer[]; expected?: number | null }) {
  const rows: { label: string; render: (o: StudentOffer) => React.ReactNode }[] = [
    { label: 'Role', render: (o) => o.role || '—' },
    { label: 'CTC', render: (o) => (
      <span className={cn('font-semibold', o.highest_ctc ? 'text-green-700' : 'text-gray-900')}>
        {o.ctc != null ? formatCTC(o.ctc) : '—'}{o.highest_ctc && <span className="ml-1 text-[10px] uppercase">highest</span>}
      </span>
    ) },
    ...(expected ? [{ label: `Meets your ${expected} LPA target`, render: (o: StudentOffer) => <Check3 value={o.meets_expected_ctc} /> }] : []),
    { label: 'Location', render: (o) => o.location || '—' },
    { label: 'Preferred location', render: (o) => <Check3 value={o.preferred_location} /> },
    { label: 'Sector', render: (o) => o.sector || '—' },
    { label: 'Joining', render: (o) => (o.joining_date ? formatDate(o.joining_date) : '—') },
    { label: 'Status', render: (o) => <span className="capitalize">{o.status}</span> },
  ]
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
      <h2 className="flex items-center gap-2 font-semibold text-gray-900">
        <Scale className="w-4 h-4 text-primary-600" />
        {offers.length > 1 ? 'Compare my offers' : 'My offer'}
      </h2>
      <div className="overflow-x-auto -mx-4 px-4">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="text-left text-xs font-medium text-gray-400 pb-2 pr-3" />
              {offers.map((o) => (
                <th key={o.id} className="text-center text-sm font-semibold text-gray-800 pb-2 px-3 min-w-[120px]">
                  {o.company_name || 'Offer'}
                  {o.is_dream_offer && <Star className="inline w-3.5 h-3.5 ml-1 text-amber-500 fill-amber-400" />}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {rows.map((r) => (
              <tr key={r.label}>
                <td className="py-2 pr-3 text-xs text-gray-500 whitespace-nowrap">{r.label}</td>
                {offers.map((o) => <td key={o.id} className="py-2 px-3 text-center text-gray-700">{r.render(o)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[11px] text-gray-400">Talk it through with your placement officer before accepting. Your college's offer policy may limit further applications.</p>
    </section>
  )
}
