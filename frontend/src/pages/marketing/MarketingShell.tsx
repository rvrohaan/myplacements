import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { ShaderBackground } from '@/components/ui/animated-shader-hero'
import { GlassmorphismNavBar } from '@/components/ui/glassmorphism-navbar'
import { apexUrl, studentPortalUrl } from '@/lib/tenant'
import { POLICY_LINKS, OPERATOR } from '@/pages/legal/policies'
import FindPortalModal from './FindPortalModal'
import { MARKETING_SECTIONS, REGISTER_ITEM } from './sections'
import SignInMenu from './SignInMenu'

/**
 * The home page's look, for the other public pages: sign-in, sign-up and the
 * policy pages when nobody is signed in.
 *
 * The nav goes to the apex rather than scrolling, because these pages are not
 * the landing page and some are not even on the same host — a college portal
 * (rit.myjobcoach.in) and the self-serve portals are separate sites. Landing
 * reads the hash on load and scrolls to the section.
 */
export default function MarketingShell({
  children,
  /** The animated hero backdrop. Off for long pages, where a moving background
   *  behind a wall of text is more distracting than it is handsome. */
  shader = true,
}: {
  children: ReactNode
  shader?: boolean
}) {
  const [finderOpen, setFinderOpen] = useState(false)

  const go = (path: string) => () => {
    window.location.href = apexUrl(path)
  }

  return (
    <div className="relative flex min-h-screen flex-col bg-black">
      {shader ? (
        <div className="fixed inset-0 z-0" aria-hidden>
          <ShaderBackground />
        </div>
      ) : (
        // Matches the landing page's darker sections, with the same blue cast.
        <div
          className="fixed inset-0 z-0 bg-gray-950"
          aria-hidden
          style={{
            backgroundImage:
              'radial-gradient(60% 50% at 50% 0%, rgba(37,99,235,.18), transparent 70%)',
          }}
        />
      )}

      <SignInMenu onFindPortal={() => setFinderOpen(true)} />

      <a
        href={apexUrl('/')}
        className="fixed top-6 left-6 z-50 hidden items-center gap-2 font-semibold tracking-tight text-white sm:flex"
      >
        <span className="h-2.5 w-2.5 rounded-full bg-gradient-to-r from-blue-400 to-cyan-400" />
        MyJobCoach
      </a>

      <GlassmorphismNavBar
        items={[
          ...MARKETING_SECTIONS.map((s) => ({
            name: s.name,
            icon: s.icon,
            action: go(s.id === 'hero' ? '/' : `/#${s.id}`),
          })),
          {
            name: REGISTER_ITEM.name,
            icon: REGISTER_ITEM.icon,
            action: () => {
              window.location.href = studentPortalUrl('/signup')
            },
          },
        ]}
      />

      {/* pt: clear of the nav pill, which is fixed at the top from sm up. */}
      <main className="relative z-10 flex flex-1 flex-col px-4 pb-16 pt-24 sm:pt-28">
        {children}
      </main>

      <footer className="relative z-10 border-t border-white/10 bg-black/40 pb-24 pt-6 backdrop-blur-sm sm:pb-6">
        <div className="mx-auto flex max-w-5xl flex-col items-center gap-3 px-6 text-xs text-gray-500 sm:flex-row sm:justify-between">
          <span>
            © {new Date().getFullYear()} MyJobCoach. Operated by {OPERATOR.name}.
          </span>
          <nav aria-label="Legal and policies" className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
            {POLICY_LINKS.map((l) => (
              <Link key={l.to} to={l.to} className="hover:text-gray-300">
                {l.label}
              </Link>
            ))}
          </nav>
        </div>
      </footer>

      {finderOpen && <FindPortalModal onClose={() => setFinderOpen(false)} />}
    </div>
  )
}
