import { Briefcase, Building2, ChevronDown, GraduationCap, LogIn } from 'lucide-react'

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { recruiterPortalUrl, studentPortalUrl } from '@/lib/tenant'

/**
 * The "Sign in" control at the top right of every public page.
 *
 * One menu rather than separate buttons: the centred nav pill leaves only
 * ~200px of room beside it on a laptop. Three doors, because there are three —
 * students who signed up themselves, anyone at a college (whose portal is on
 * its own subdomain, hence the finder), and employers' HR.
 *
 * Presentational: the Find Portal modal belongs to the page, which already has
 * other ways to open it.
 */
export default function SignInMenu({ onFindPortal }: { onFindPortal: () => void }) {
  const item = 'cursor-pointer rounded-lg px-3 py-2.5 focus:bg-white/10 focus:text-white'
  return (
    <div className="fixed top-6 right-4 z-50 sm:right-6">
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger
          className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white shadow-lg outline-none transition-colors hover:bg-white/20 focus-visible:ring-2 focus-visible:ring-sky-400"
          style={{ backdropFilter: 'blur(20px) saturate(180%)', WebkitBackdropFilter: 'blur(20px) saturate(180%)' }}
        >
          <LogIn className="h-4 w-4" aria-hidden />
          Sign in
          <ChevronDown className="h-3.5 w-3.5 opacity-70" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="end"
          sideOffset={8}
          className="w-60 rounded-xl border-white/15 bg-slate-900/95 p-1.5 text-white shadow-xl"
        >
          <DropdownMenuItem asChild className={item}>
            <a href={studentPortalUrl('/login')} className="flex items-start gap-3">
              <GraduationCap className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
              <span>
                <span className="block text-sm font-medium">Student sign in</span>
                <span className="block text-xs text-gray-400">Signed up on your own</span>
              </span>
            </a>
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={onFindPortal} className={item}>
            <span className="flex items-start gap-3">
              <Building2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
              <span>
                <span className="block text-sm font-medium">College students &amp; staff</span>
                <span className="block text-xs text-gray-400">Find your college's portal</span>
              </span>
            </span>
          </DropdownMenuItem>
          <DropdownMenuItem asChild className={item}>
            <a href={recruiterPortalUrl('/login')} className="flex items-start gap-3">
              <Briefcase className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden />
              <span>
                <span className="block text-sm font-medium">Recruiter sign in</span>
                <span className="block text-xs text-gray-400">Hiring teams and HR</span>
              </span>
            </a>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}
