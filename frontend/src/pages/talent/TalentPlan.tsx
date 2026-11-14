import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Lock } from 'lucide-react'
import api from '@/lib/api'
import { openCheckout } from '@/lib/cashfree'
import { useToast } from '@/components/ui/toast'
import type { BillingPeriod, CheckoutSession, TalentPlan as Plan } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { apiError } from '@/pages/portal/coach-ui'
import { useTalent } from './TalentLayout'

type Paid = 'premium' | 'gold'
const PERIODS: BillingPeriod[] = ['year', 'month']

/** The company's plan: profile views this month, and buying more through
 *  Cashfree. One plan covers everyone at the company. */
export default function TalentPlan() {
  const { account, refresh } = useTalent()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [data, setData] = useState<Plan>(account.plan)
  const [busy, setBusy] = useState<string | null>(null)

  const confirm = async (orderId: string, cancelled = false) => {
    try {
      const { data: res } = await api.post<{ paid: boolean; plan: Plan }>(
        `/talent/plan/orders/${encodeURIComponent(orderId)}/confirm`)
      setData(res.plan)
      refresh()
      if (res.paid) toast.success(`Payment received. ${account.org.name} is on ${res.plan.label}${res.plan.ends_on ? ` until ${formatDate(res.plan.ends_on)}` : ''}.`)
      else if (!cancelled) toast.info('The payment hasn’t gone through yet. If money left your account, your plan will appear here within a few minutes.')
    } catch (e) {
      toast.error(apiError(e, 'Could not check the payment. Refresh the page in a minute.'))
    }
  }

  useEffect(() => {
    api.get<Plan>('/talent/plan').then((r) => setData(r.data)).catch(() => {})
    const returned = params.get('order_id')
    if (returned) {
      setParams({}, { replace: true })
      confirm(returned)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const buy = async (plan: Paid, period: BillingPeriod) => {
    setBusy(`${plan}:${period}`)
    try {
      const { data: session } = await api.post<CheckoutSession>('/talent/plan/checkout', { plan, period })
      let cancelled = false
      try {
        const result = await openCheckout(session.payment_session_id, session.mode)
        if (result.error) {
          cancelled = true
          toast.info(result.error.message ? `Payment not completed: ${result.error.message}` : 'Payment not completed.')
        }
      } catch {
        toast.error('Could not open the payment window. Please try again.')
        return
      }
      await confirm(session.order_id, cancelled)
    } catch (e) {
      toast.error(apiError(e, 'Could not start the payment. Please try again.'))
    } finally {
      setBusy(null)
    }
  }

  const { used, limit } = data.views
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Plan</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Searching is unlimited. Your plan sets how many new student profiles {account.org.name} can open each month;
          a profile you’ve opened stays open for your whole team.
        </p>
      </div>

      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-sm text-gray-600">
            {account.org.name} is on <strong className="text-gray-900">{data.label}</strong>
            {data.ends_on && ` until ${formatDate(data.ends_on)}`}.
          </p>
          <p className="text-xs text-gray-400">Resets on {formatDate(data.resets_on)}</p>
        </div>
        <div className="mt-3 flex justify-between text-sm">
          <span className="text-gray-700">New profiles opened this month</span>
          <span className={cn('tabular-nums font-medium', used >= limit ? 'text-red-700' : 'text-gray-900')}>{used} of {limit}</span>
        </div>
        <div className="h-1.5 mt-1 rounded-full bg-gray-100 overflow-hidden" role="progressbar"
          aria-valuemin={0} aria-valuemax={limit} aria-valuenow={used} aria-label={`${used} of ${limit} profiles opened`}>
          <div className={cn('h-full rounded-full', used >= limit ? 'bg-red-500' : 'bg-primary-500')}
            style={{ width: `${Math.min(used / Math.max(limit, 1), 1) * 100}%` }} />
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {data.plans.map((p) => {
          const current = p.plan === data.plan
          const offer = p.plan === 'free' ? null : data.checkout.plans[p.plan as Paid]
          return (
            <div key={p.plan} className={cn('bg-white rounded-xl border p-5 flex flex-col gap-3', current ? 'border-primary-300 ring-1 ring-primary-200' : 'border-gray-200')}>
              <div>
                <p className="font-semibold text-gray-900">{p.label}{current && <span className="ml-2 text-[11px] font-medium text-primary-700">Your plan</span>}</p>
                <p className="text-xs text-gray-500">
                  {p.price_inr.month ? `₹${p.price_inr.month.toLocaleString('en-IN')}/month · ₹${p.price_inr.year.toLocaleString('en-IN')}/year` : 'Free'}
                </p>
              </div>
              <p className="text-2xl font-semibold tabular-nums text-gray-900">{p.profile_views}<span className="text-sm font-normal text-gray-500"> profiles a month</span></p>
              {offer && (offer.reason ? <p className="text-xs text-gray-500 mt-auto">{offer.reason}</p> : (
                <div className="flex flex-col gap-1.5 mt-auto">
                  {PERIODS.map((period) => (
                    <button key={period} type="button" disabled={!data.checkout.enabled || busy !== null}
                      onClick={() => buy(p.plan as Paid, period)}
                      className={cn('px-3 py-1.5 rounded-lg text-sm font-medium border disabled:opacity-50 disabled:cursor-not-allowed',
                        period === 'year' ? 'bg-primary-600 text-white border-primary-600 hover:bg-primary-700'
                          : 'bg-white text-gray-800 border-gray-300 hover:bg-gray-50')}>
                      {busy === `${p.plan}:${period}` ? 'Opening…'
                        : `${current ? 'Extend' : 'Get'} · ₹${p.price_inr[period].toLocaleString('en-IN')}/${period}`}
                    </button>
                  ))}
                  {offer.starts_on && offer.starts_on > new Date().toISOString().slice(0, 10) &&
                    <p className="text-[11px] text-gray-500">Starts {formatDate(offer.starts_on)}, when your current {p.label} ends.</p>}
                </div>
              ))}
            </div>
          )
        })}
      </section>
      <p className="text-xs text-gray-500 flex items-start gap-1.5">
        <Lock className="w-3.5 h-3.5 shrink-0 mt-px" aria-hidden="true" />
        {data.checkout.enabled ? 'Pay once; plans don’t renew automatically. Payments are handled by Cashfree.' : 'Online payment isn’t available yet.'}
      </p>

      {data.purchases.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-5">
          <h2 className="font-semibold text-gray-800">Payments</h2>
          <ul className="mt-2 divide-y divide-gray-100 text-sm">
            {data.purchases.map((o) => (
              <li key={o.order_id} className="py-2 flex flex-wrap justify-between gap-2">
                <span className="text-gray-700">{o.plan === 'gold' ? 'Gold' : 'Premium'}, 1 {o.period}
                  <span className="text-xs text-gray-400 ml-2">{o.order_id}</span></span>
                <span className="tabular-nums text-gray-900">₹{o.amount_inr.toLocaleString('en-IN')}
                  {o.paid_at && <span className="text-xs text-gray-500 ml-2">{formatDate(o.paid_at)}</span>}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
