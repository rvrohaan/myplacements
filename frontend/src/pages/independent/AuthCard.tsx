import type { ReactNode } from 'react'
import { BriefcaseBusiness, GraduationCap } from 'lucide-react'
import MarketingShell from '@/pages/marketing/MarketingShell'
import { selfServePortal } from './portal'

/** The frame around every sign-in screen on the student and recruiter portals.
 *
 *  Sits on the home page's backdrop with its nav, so somebody who lands here
 *  before signing up can still reach the rest of the site. */
export default function AuthCard({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children: ReactNode }) {
  const portal = selfServePortal()
  const Icon = portal.kind === 'employer' ? BriefcaseBusiness : GraduationCap
  return (
    <MarketingShell>
      <div className="flex flex-1 items-center justify-center">
        <div className="w-full max-w-md rounded-2xl border border-white/10 bg-white/[0.06] p-8 shadow-2xl backdrop-blur-xl">
          <div className="mb-8 flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500">
              <Icon className="h-6 w-6 text-white" />
            </div>
            <div>
              <p className="text-xl font-bold text-white">MyJobCoach</p>
              <p className="text-xs text-gray-400">{portal.audience}</p>
            </div>
          </div>
          <h1 className="mb-1 text-2xl font-semibold text-white">{title}</h1>
          {subtitle && <p className="mb-6 text-sm text-gray-400">{subtitle}</p>}
          {children}
        </div>
      </div>
    </MarketingShell>
  )
}

export const fieldClass =
  'w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-gray-500 ' +
  'focus:border-sky-400/50 focus:outline-none focus:ring-2 focus:ring-sky-400/60'
export const submitClass =
  'w-full rounded-lg bg-gradient-to-r from-blue-500 to-cyan-500 py-2.5 font-medium text-white ' +
  'transition hover:from-blue-400 hover:to-cyan-400 disabled:opacity-60'
