import { useEffect } from 'react'
import { Outlet, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  MessageSquare,
  FileText,
  Target,
  Briefcase,
  Compass,
  CalendarCheck,
  ListChecks,
  SquareUser,
  HandHeart,
  Trophy,
  GraduationCap,
  TrendingUp,
  Crosshair,
  Gem,
  Radar,
  Building2,
  ScrollText,
  Medal,
  BookOpenCheck,
  Map as MapIcon,
  Newspaper,
  Library,
  Code2,
  Lightbulb,
} from 'lucide-react'
import { useAuthStore } from '@/store/authStore'
import { useDriveAlerts } from '@/store/driveAlerts'
import { SideNav, type SideNavItem } from '@/components/ui/sidebar'

/** Also used by the policy pages, which wear this sidebar when a student is
 *  signed in. */
export const NAV: SideNavItem[] = [
  { to: '/portal', label: 'Home', icon: LayoutDashboard, end: true },
  { to: '/portal/roadmap', label: 'Roadmap', icon: MapIcon },
  { to: '/portal/plan', label: 'My Plan', icon: CalendarCheck },
  { to: '/portal/progress', label: 'Progress', icon: TrendingUp },
  { to: '/portal/career', label: 'Career', icon: Compass },
  { to: '/portal/employers', label: 'Target an Employer', icon: Crosshair },
  { to: '/portal/companies', label: 'Companies', icon: Building2 },
  { to: '/portal/tech-news', label: 'MyTechRadar', icon: Newspaper },
  { to: '/portal/practice', label: 'Mock Practice', icon: MessageSquare },
  { to: '/portal/coding', label: 'Coding Practice', icon: Code2 },
  { to: '/portal/drives', label: 'Jobs & Drives', icon: Briefcase },
  { to: '/portal/applications', label: 'Applications', icon: ListChecks },
  { to: '/portal/competitions', label: 'Competitions', icon: Medal },
  { to: '/portal/exams', label: 'Exams', icon: BookOpenCheck },
  { to: '/portal/learning', label: 'Learn', icon: Library },
  { to: '/portal/projects', label: 'Project Ideas', icon: Lightbulb },
  { to: '/portal/achievements', label: 'Achievements', icon: Trophy },
  { to: '/portal/passport', label: 'Passport', icon: SquareUser },
  { to: '/portal/visibility', label: 'Get Found', icon: Radar },
  { to: '/portal/mentoring', label: 'Mentoring', icon: HandHeart },
  { to: '/portal/skills', label: 'Skill Report', icon: Target },
  { to: '/portal/resume-builder', label: 'My Resume', icon: ScrollText },
  { to: '/portal/resume', label: 'Resume Review', icon: FileText },
  { to: '/portal/subscription', label: 'Subscription', icon: Gem },
]

/**
 * The student portal shell: the same collapsible rail as the staff app, so the
 * portal can keep growing without the tab strip it used to have running off
 * the edge of the screen.
 */
export default function StudentLayout() {
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const newCount = useDriveAlerts((s) => s.newCount)
  const refresh = useDriveAlerts((s) => s.refresh)

  // Compute the "new drives" badge once when the portal loads.
  useEffect(() => {
    refresh()
  }, [refresh])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  // A student with no college has no drives, applications or college mentors;
  // they get the platform's job openings instead.
  const independent = !user?.college_id
  const COLLEGE_ONLY = ['/portal/drives', '/portal/applications', '/portal/mentoring']
  const nav = independent
    ? [...NAV.filter((n) => !COLLEGE_ONLY.includes(n.to)).slice(0, 4),
       { to: '/portal/openings', label: 'Job Openings', icon: Briefcase },
       ...NAV.filter((n) => !COLLEGE_ONLY.includes(n.to)).slice(4)]
    : NAV
  const items = nav.map((n) => (n.to === '/portal/drives' ? { ...n, badge: newCount } : n))

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <SideNav items={items} onLogout={handleLogout} />
      {/* pad past the collapsed (3.05rem) rail; it overlays content when expanded on hover */}
      <div className="flex flex-col flex-1 min-w-0 pl-[3.05rem]">
        <header className="h-[54px] shrink-0 bg-white/70 backdrop-blur-md border-b border-gray-200/80 flex items-center justify-between px-6">
          {/* Every portal page carries its own heading, so the header names the
              portal rather than repeating the page title. */}
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 bg-gradient-to-br from-blue-500 to-cyan-500 rounded-lg flex items-center justify-center shadow-sm shadow-blue-500/30">
              <GraduationCap className="w-4 h-4 text-white" />
            </div>
            <p className="text-sm font-semibold text-gray-900">Student Portal</p>
          </div>
          <span className="text-sm text-gray-600 hidden sm:inline">{user?.full_name}</span>
        </header>
        <main className="flex-1 overflow-auto">
          <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
