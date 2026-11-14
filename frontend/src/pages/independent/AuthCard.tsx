import type { ReactNode } from 'react'
import { BriefcaseBusiness, GraduationCap } from 'lucide-react'
import { selfServePortal } from './portal'

/** The frame around every sign-in screen on the student and recruiter portals. */
export default function AuthCard({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children: ReactNode }) {
  const portal = selfServePortal()
  const Icon = portal.kind === 'employer' ? BriefcaseBusiness : GraduationCap
  return (
    <div className="min-h-screen bg-gradient-to-br from-primary-900 to-primary-700 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-8">
        <div className="flex items-center gap-3 mb-8">
          <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-cyan-500 rounded-xl flex items-center justify-center">
            <Icon className="w-6 h-6 text-white" />
          </div>
          <div>
            <p className="text-xl font-bold text-gray-900">MyPlacement.AI</p>
            <p className="text-xs text-gray-500">{portal.audience}</p>
          </div>
        </div>
        <h1 className="text-2xl font-semibold text-gray-800 mb-1">{title}</h1>
        {subtitle && <p className="text-sm text-gray-500 mb-6">{subtitle}</p>}
        {children}
      </div>
    </div>
  )
}

export const fieldClass =
  'w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500'
export const submitClass =
  'w-full bg-primary-600 hover:bg-primary-700 text-white font-medium py-2.5 rounded-lg disabled:opacity-60 transition-colors'
