import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, Crown, Gem, Lock, Sparkles } from 'lucide-react'
import api from '@/lib/api'
import { openCheckout } from '@/lib/cashfree'
import { useToast } from '@/components/ui/toast'
import type { BillingPeriod, CheckoutSession, PlanKey, Subscription as SubscriptionView } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { apiError, ErrorNote } from './coach-ui'

/**
 * The student's plan: what this month's allowances are and how much is used,
 * how the plans compare, buying Premium or Gold through Cashfree, and what is
 * free on every plan.
 */

type Paid = 'premium' | 'gold'
const PERIODS: BillingPeriod[] = ['year', 'month']

const PLAN_STYLE: Record<PlanKey, { icon: typeof Gem; badge: string; ring: string }> = {
  free: { icon: Sparkles, badge: 'bg-gray-100 text-gray-700 border-gray-200', ring: 'border-gray-200' },
  premium: { icon: Gem, badge: 'bg-blue-50 text-blue-700 border-blue-200', ring: 'border-blue-300' },
  gold: { icon: Crown, badge: 'bg-amber-50 text-amber-800 border-amber-200', ring: 'border-amber-300' },
}

export default function Subscription() {
  const [data, setData] = useState<SubscriptionView | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [params, setParams] = useSearchParams()
  const toast = useToast()

  // Only our server, asking Cashfree, can say whether an order was paid.
  const confirm = async (orderId: string, cancelled = false) => {
    try {
      const { data: res } = await api.post<{ paid: boolean; subscription: SubscriptionView }>(
        `/portal/me/subscription/orders/${encodeURIComponent(orderId)}/confirm`)
      setData(res.subscription)
      if (res.paid) {
        const s = res.subscription
        toast.success(`Payment received. You're on ${s.label}${s.ends_on ? ` until ${formatDate(s.ends_on)}` : ''}.`)
      } else if (!cancelled) {
        toast.info('The payment hasn’t gone through yet. If money left your account, your plan will appear here within a few minutes.')
      }
    } catch (e) {
      toast.error(apiError(e, 'Could not check the payment. Refresh the page in a minute.'))
    }
  }

  useEffect(() => {
    api.get<SubscriptionView>('/portal/me/subscription')
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load your plan.')))
    // Back from a payment page that redirected instead of using the pop-up.
    const returned = params.get('order_id')
    if (returned) {
      setParams({}, { replace: true })
      confirm(returned)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const buy = async (plan: Paid, period: BillingPeriod) => {
    setBusy(`${plan}:${period}`)
    try {
      const { data: session } = await api.post<CheckoutSession>('/portal/me/subscription/checkout', { plan, period })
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

  if (error) return <ErrorNote text={error} />
  if (!data) return <div className="text-sm text-gray-400">Loading…</div>

  const style = PLAN_STYLE[data.plan]
  const Icon = style.icon
  const where = data.source === 'college' ? 'through your college'
    : data.source === 'personal' ? 'on your account' : null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Subscription</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          The AI coaching features, and how many companies you can open in the company directory, have a monthly allowance. Everything you need to find and apply for jobs is free on every plan.
        </p>
      </div>

      <section className={cn('bg-white rounded-xl border p-5', style.ring)}>
        <div className="flex flex-wrap items-center gap-3">
          <span className={cn('inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-sm font-semibold', style.badge)}>
            <Icon className="w-4 h-4" aria-hidden="true" />{data.label}
          </span>
          <p className="text-sm text-gray-600">
            {where ? `You're on ${data.label} ${where}` : "You're on the Free plan"}
            {data.ends_on && ` until ${formatDate(data.ends_on)}`}.
          </p>
          <p className="text-xs text-gray-400 sm:ml-auto">Allowances reset on {formatDate(data.resets_on)}</p>
        </div>
        <ul className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3">
          {data.features.map((f) => {
            const left = Math.max(f.limit - f.used, 0)
            const share = f.limit ? Math.min(f.used / f.limit, 1) : 1
            return (
              <li key={f.key}>
                <div className="flex justify-between gap-2 text-sm">
                  <span className="text-gray-700">{f.label}</span>
                  <span className={cn('tabular-nums font-medium shrink-0', left === 0 ? 'text-red-700' : 'text-gray-900')}>
                    {f.used} of {f.limit}
                  </span>
                </div>
                <div className="h-1.5 mt-1 rounded-full bg-gray-100 overflow-hidden" role="progressbar"
                  aria-valuemin={0} aria-valuemax={f.limit} aria-valuenow={f.used} aria-label={`${f.label}: ${f.used} of ${f.limit} used`}>
                  <div className={cn('h-full rounded-full', left === 0 ? 'bg-red-500' : 'bg-primary-500')} style={{ width: `${share * 100}%` }} />
                </div>
              </li>
            )
          })}
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-800">Compare plans</h2>
        <div className="overflow-x-auto bg-white rounded-xl border border-gray-200">
          <table className="w-full text-sm min-w-[520px]">
            <thead>
              <tr className="border-b border-gray-100">
                <th className="text-left font-medium text-gray-500 px-4 py-3">Each month</th>
                {data.plans.map((p) => (
                  <th key={p.plan} className={cn('text-left px-4 py-3', p.plan === data.plan && 'bg-primary-50')}>
                    <span className="font-semibold text-gray-900">{p.label}</span>
                    {p.plan === data.plan && <span className="ml-1.5 text-[11px] font-medium text-primary-700">Your plan</span>}
                    <p className="text-xs font-normal text-gray-500">
                      {p.price_inr.year ? `₹${p.price_inr.year.toLocaleString('en-IN')}/year · ₹${p.price_inr.month}/month` : 'Free forever'}
                    </p>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.features.map((f) => (
                <tr key={f.key} className="border-t border-gray-100">
                  <td className="px-4 py-2 text-gray-700">{f.label}</td>
                  {data.plans.map((p) => (
                    <td key={p.plan} className={cn('px-4 py-2 tabular-nums text-gray-900', p.plan === data.plan && 'bg-primary-50/60')}>
                      {p.allowances[f.key]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-gray-200">
                <td className="px-4 py-3 align-top text-xs text-gray-500">
                  {data.checkout.enabled ? 'Pay once. Plans don’t renew automatically.' : 'Online payment isn’t available yet.'}
                </td>
                {data.plans.map((p) => {
                  const here = p.plan === data.plan && 'bg-primary-50/60'
                  if (p.plan === 'free') return <td key={p.plan} className={cn('px-4 py-3', here)} />
                  const offer = data.checkout.plans[p.plan as Paid]
                  const later = offer.starts_on && offer.starts_on > new Date().toISOString().slice(0, 10) ? offer.starts_on : null
                  return (
                    <td key={p.plan} className={cn('px-4 py-3 align-top', here)}>
                      {offer.reason ? (
                        <p className="text-xs text-gray-500">{offer.reason}</p>
                      ) : (
                        <div className="flex flex-col gap-1.5 max-w-[12rem]">
                          {PERIODS.map((period) => (
                            <button key={period} type="button"
                              disabled={!data.checkout.enabled || busy !== null}
                              onClick={() => buy(p.plan as Paid, period)}
                              className={cn('px-3 py-1.5 rounded-lg text-sm font-medium border disabled:opacity-50 disabled:cursor-not-allowed',
                                period === 'year'
                                  ? 'bg-primary-600 text-white border-primary-600 hover:bg-primary-700'
                                  : 'bg-white text-gray-800 border-gray-300 hover:bg-gray-50')}>
                              {busy === `${p.plan}:${period}` ? 'Opening…'
                                : `${p.plan === data.plan ? 'Extend' : 'Get'} · ₹${p.price_inr[period].toLocaleString('en-IN')}/${period}`}
                            </button>
                          ))}
                          {later && <p className="text-[11px] text-gray-500">Starts {formatDate(later)}, when your current {p.label} ends.</p>}
                        </div>
                      )}
                    </td>
                  )
                })}
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="text-xs text-gray-500 flex items-start gap-1.5">
          <Lock className="w-3.5 h-3.5 shrink-0 mt-px" aria-hidden="true" />
          Payments are handled by Cashfree; we never see your card or UPI details. If your college has a Premium or Gold plan, every student gets it automatically.
        </p>
      </section>

      {data.purchases.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-5">
          <h2 className="font-semibold text-gray-800">Your payments</h2>
          <ul className="mt-2 divide-y divide-gray-100 text-sm">
            {data.purchases.map((o) => (
              <li key={o.order_id} className="py-2 flex flex-wrap justify-between gap-2">
                <span className="text-gray-700">
                  {o.plan === 'gold' ? 'Gold' : 'Premium'}, 1 {o.period}
                  <span className="text-xs text-gray-400 ml-2">{o.order_id}</span>
                </span>
                <span className="tabular-nums text-gray-900">
                  ₹{o.amount_inr.toLocaleString('en-IN')}
                  {o.paid_at && <span className="text-xs text-gray-500 ml-2">{formatDate(o.paid_at)}</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <h2 className="font-semibold text-gray-800">Free on every plan</h2>
        <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-1.5">
          {data.always_free.map((x) => (
            <li key={x} className="flex items-start gap-2 text-sm text-gray-700">
              <Check className="w-4 h-4 text-green-600 shrink-0 mt-0.5" aria-hidden="true" />{x}
            </li>
          ))}
        </ul>
        <p className="text-xs text-gray-400 mt-3">No plan changes how recruiters see you or where you appear in their lists.</p>
      </section>
    </div>
  )
}
