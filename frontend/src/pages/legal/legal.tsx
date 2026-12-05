import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { useAuthStore } from '@/store/authStore'
import MarketingShell from '@/pages/marketing/MarketingShell'
import { EFFECTIVE_DATE, OPERATOR, POLICY_LINKS } from './policies'
import PolicyChrome from './PolicyChrome'

/**
 * The compliance pages — privacy, terms, refunds, contact — and the frame they
 * share. Payment gateways check these exist and agree with each other before
 * they verify a site, so the operator details and the effective date live in
 * policies.ts once rather than being retyped on four pages.
 *
 * They are registered on every host (apex, students.*, recruiters.*, admin.*
 * and every college subdomain), so a link to /terms works wherever someone is.
 *
 * Two presentations, because the reader is in one of two places:
 *  - signed out, they came from the marketing site, so the page wears the home
 *    page's backdrop and nav and can send them back into it;
 *  - signed in, they came from inside the app, so the page keeps their portal's
 *    sidebar and stays light and document-like.
 */

export { EFFECTIVE_DATE, OPERATOR, POLICY_LINKS }

/** The operator block that closes every policy page. */
export function ContactBlock() {
  return (
    <div className="legal-contact mt-10 rounded-xl border p-5 text-sm">
      <p className="legal-contact-title font-semibold">Contact</p>
      <p className="mt-2">Operated by {OPERATOR.name}</p>
      <p>{OPERATOR.location}</p>
      <p>
        Email: <a href={`mailto:${OPERATOR.email}`}>{OPERATOR.email}</a>
      </p>
    </div>
  )
}

/** Footer for the light, signed-in presentation. Signed out, MarketingShell
 *  draws its own dark one from the same POLICY_LINKS. */
function PolicyFooter() {
  return (
    <footer className="mt-12 border-t border-gray-200 pt-6">
      <div className="flex flex-col gap-3 text-xs text-gray-500 sm:flex-row sm:items-center sm:justify-between">
        <span>
          © {new Date().getFullYear()} MyJobCoach. Operated by {OPERATOR.name}.
        </span>
        <nav aria-label="Legal and policies" className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {POLICY_LINKS.map((l) => (
            <Link key={l.to} to={l.to} className="hover:text-primary-600 hover:underline">
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </footer>
  )
}

function Body({ title, effective, dark, children }: {
  title: string
  effective: boolean
  dark: boolean
  children: ReactNode
}) {
  return (
    <div className={`legal-body ${dark ? 'on-dark' : ''}`}>
      <h1 className={`text-3xl font-bold tracking-tight ${dark ? 'text-white' : 'text-gray-900'}`}>
        {title}
      </h1>
      {effective && (
        <p className={`mt-2 text-sm ${dark ? 'text-gray-400' : 'text-gray-500'}`}>
          Effective date: {EFFECTIVE_DATE}
        </p>
      )}
      {children}
    </div>
  )
}

export function LegalPage({
  title,
  effective = true,
  children,
}: {
  title: string
  /** Contact Us is a form, not a policy, so it shows no effective date. */
  effective?: boolean
  children: ReactNode
}) {
  const signedIn = useAuthStore((s) => !!s.token)

  if (signedIn) {
    return (
      <PolicyChrome>
        <Body title={title} effective={effective} dark={false}>
          {children}
        </Body>
        <PolicyFooter />
      </PolicyChrome>
    )
  }

  return (
    <MarketingShell shader={false}>
      <div className="mx-auto w-full max-w-3xl rounded-2xl border border-white/10 bg-white/[0.04] p-6 backdrop-blur-sm sm:p-10">
        <Body title={title} effective={effective} dark>
          {children}
        </Body>
      </div>
    </MarketingShell>
  )
}
