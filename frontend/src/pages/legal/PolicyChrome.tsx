import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'

import { SessionNavBar, SideNav } from '@/components/ui/sidebar'
import { useAuthStore } from '@/store/authStore'
import { home } from '@/routes/guards'
import { NAV as STUDENT_NAV } from '@/pages/portal/StudentLayout'
import { NAV as TALENT_NAV } from '@/pages/talent/TalentLayout'

/**
 * A policy page opened by somebody who is already signed in.
 *
 * They came from inside the app, so they get their own portal's sidebar and a
 * way back rather than the marketing nav, which would take them off to a
 * sign-up they do not need. Mentors and company recruiters have no sidebar of
 * their own — their workspace is a single page — so they get the back link
 * alone.
 */
export default function PolicyChrome({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const role = useAuthStore((s) => s.user?.role)
  const logout = useAuthStore((s) => s.logout)

  const signOut = () => {
    logout()
    navigate('/login')
  }

  const portal =
    role === 'student' ? { back: '/portal', label: 'Student Portal' }
      : role === 'employer' ? { back: '/talent', label: 'Recruiter Portal' }
        : role === 'mentor' ? { back: '/mentor', label: 'Mentor workspace' }
          : role === 'recruiter' ? { back: '/recruiter', label: 'Recruiter workspace' }
            : { back: home(), label: 'Dashboard' }

  const sidebar =
    role === 'student' ? <SideNav items={STUDENT_NAV} onLogout={signOut} />
      : role === 'employer' ? <SideNav items={TALENT_NAV} onLogout={signOut} />
        : role === 'mentor' || role === 'recruiter' ? null
          : <SessionNavBar />

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      {sidebar}
      {/* pad past the collapsed (3.05rem) rail, as the portal shells do */}
      <div className={`flex min-w-0 flex-1 flex-col ${sidebar ? 'pl-[3.05rem]' : ''}`}>
        <header className="flex h-[54px] shrink-0 items-center border-b border-gray-200/80 bg-white/70 px-6 backdrop-blur-md">
          <Link
            to={portal.back}
            className="flex items-center gap-2 text-sm font-medium text-gray-600 hover:text-primary-600"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden />
            Back to {portal.label}
          </Link>
        </header>
        <main className="flex-1 overflow-auto">
          <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">{children}</div>
        </main>
      </div>
    </div>
  )
}
