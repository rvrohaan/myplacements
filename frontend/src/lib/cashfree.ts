/**
 * Cashfree's checkout, loaded on demand from Cashfree's own CDN - the same
 * v3 SDK MyOBE uses. Only the Subscription page needs it, so nobody else
 * pays for the script.
 */

const SDK_URL = 'https://sdk.cashfree.com/js/v3/cashfree.js'

export interface CheckoutResult {
  error?: { message?: string }
  paymentDetails?: { paymentMessage?: string }
}

interface CashfreeInstance {
  checkout(options: { paymentSessionId: string; redirectTarget: '_modal' | '_self' }): Promise<CheckoutResult>
}

declare global {
  interface Window {
    Cashfree?: (options: { mode: 'sandbox' | 'production' }) => CashfreeInstance
  }
}

let loading: Promise<void> | null = null

function loadSdk(): Promise<void> {
  if (window.Cashfree) return Promise.resolve()
  loading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = SDK_URL
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => { loading = null; reject(new Error('Could not load Cashfree')) }
    document.head.appendChild(script)
  })
  return loading
}

/** Open Cashfree's payment window for a session our server created. Resolves
 * when the window closes - which says nothing about whether the student paid;
 * only our server, asking Cashfree, can say that. */
export async function openCheckout(paymentSessionId: string, mode: 'sandbox' | 'production'): Promise<CheckoutResult> {
  await loadSdk()
  if (!window.Cashfree) throw new Error('Could not load Cashfree')
  return window.Cashfree({ mode }).checkout({ paymentSessionId, redirectTarget: '_modal' })
}
