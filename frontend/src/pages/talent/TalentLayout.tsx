import { useCallback, useEffect, useState } from 'react'
import { Outlet, useNavigate, useOutletContext } from 'react-router-dom'
import { BriefcaseBusiness, Clock, Gem, Search, ShieldAlert, Star } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import { SideNav, type SideNavItem } from '@/components/ui/sidebar'
import type { EmployerAccount } from '@/types'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'

/** Also used by the policy pages when a recruiter is signed in. */
export const NAV: SideNavItem[] = [
  { to: '/talent', label: 'Find students', icon: Search, end: true },
  { to: '/talent/shortlist', label: 'Shortlist', icon: Star },
  { to: '/talent/plan', label: 'Plan', icon: Gem },
]

export interface TalentContext {
  account: EmployerAccount
  /** Re-read the account, e.g. after opening a profile used a view. */
  refresh: () => void
}

export function useTalent() {
  return useOutletContext<TalentContext>()
}

/** The recruiter portal shell. Until the company is approved, the only page is
 *  the one that says so. */
export default function TalentLayout() {
  const navigate = useNavigate()
  const logout = useAuthStore((s) => s.logout)
  const [account, setAccount] = useState<EmployerAccount | null>(null)
  const [error, setError] = useState('')

  const refresh = useCallback(() => {
    api.get<EmployerAccount>('/talent/me')
      .then((r) => setAccount(r.data))
      .catch((e) => setError(apiError(e, 'Could not load your account.')))
  }, [])
  useEffect(refresh, [refresh])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <SideNav items={account?.org.approved ? NAV : []} onLogout={handleLogout} />
      <div className="flex flex-col flex-1 min-w-0 pl-[3.05rem]">
        <header className="h-[54px] shrink-0 bg-white/70 backdrop-blur-md border-b border-gray-200/80 flex items-center justify-between px-6">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 bg-gradient-to-br from-blue-500 to-cyan-500 rounded-lg flex items-center justify-center shadow-sm shadow-blue-500/30">
              <BriefcaseBusiness className="w-4 h-4 text-white" />
            </div>
            <p className="text-sm font-semibold text-gray-900">Recruiter Portal</p>
          </div>
          {account && (
            <span className="text-sm text-gray-600 hidden sm:inline">
              {account.name} <span className="text-gray-400">· {account.org.name}</span>
            </span>
          )}
        </header>
        <main className="flex-1 overflow-auto">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6">
            {error ? <ErrorNote text={error} />
              : !account ? <div className="text-sm text-gray-400">Loading…</div>
                : account.org.approved ? <Outlet context={{ account, refresh } satisfies TalentContext} />
                  : <AwaitingApproval account={account} />}
          </div>
        </main>
      </div>
    </div>
  )
}

function AwaitingApproval({ account }: { account: EmployerAccount }) {
  const pending = account.org.status === 'pending'
  const Icon = pending ? Clock : ShieldAlert
  return (
    <div className="max-w-xl mx-auto mt-10 bg-white rounded-xl border border-gray-200 p-6">
      <Icon className={pending ? 'w-8 h-8 text-amber-500' : 'w-8 h-8 text-red-500'} aria-hidden="true" />
      <h1 className="mt-3 text-xl font-semibold text-gray-900">
        {pending ? `We’re checking ${account.org.name}` : `${account.org.name}’s account isn’t active`}
      </h1>
      {pending ? (
        <p className="mt-2 text-sm text-gray-600">
          Students share their profiles here on the understanding that only real employers see them, so we confirm
          every new company before it can search. We’ll email <strong>{account.email}</strong> when it’s done —
          usually within a working day.
        </p>
      ) : (
        <p className="mt-2 text-sm text-gray-600">
          {account.org.review_note || 'Contact us if you think this is a mistake.'}
        </p>
      )}
      <dl className="mt-4 text-sm text-gray-500 space-y-1">
        <div><dt className="inline">Company email domain: </dt><dd className="inline text-gray-800">{account.org.email_domain}</dd></div>
        {account.org.website && <div><dt className="inline">Website: </dt><dd className="inline text-gray-800">{account.org.website}</dd></div>}
      </dl>
    </div>
  )
}
