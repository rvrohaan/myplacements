import { useState } from 'react'
import { ArrowRight, ChevronDown, CircleDashed, Sparkles } from 'lucide-react'
import type { ReadinessBand, RoleReadiness } from '@/types'
import { cn } from '@/lib/utils'

/** The API's `detail` when it sent one (the coach's 503/429 messages are
 *  written for students), otherwise a fallback. */
export function apiError(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

export const BAND: Record<ReadinessBand, { label: string; text: string; ring: string; bg: string }> = {
  ready: { label: 'Ready', text: 'text-green-700', ring: 'stroke-green-500', bg: 'bg-green-50' },
  almost: { label: 'Almost there', text: 'text-amber-700', ring: 'stroke-amber-500', bg: 'bg-amber-50' },
  building: { label: 'Building up', text: 'text-orange-700', ring: 'stroke-orange-500', bg: 'bg-orange-50' },
  not_assessed: { label: 'Not assessed', text: 'text-gray-500', ring: 'stroke-gray-300', bg: 'bg-gray-50' },
}

export const AREA_STYLES: Record<string, string> = {
  aptitude: 'bg-violet-50 text-violet-700',
  coding: 'bg-blue-50 text-blue-700',
  technical: 'bg-sky-50 text-sky-700',
  communication: 'bg-pink-50 text-pink-700',
  interview: 'bg-amber-50 text-amber-700',
  resume: 'bg-emerald-50 text-emerald-700',
  project: 'bg-teal-50 text-teal-700',
  company: 'bg-indigo-50 text-indigo-700',
}

export function ScoreRing({ score, band, size = 88 }: { score: number | null; band: ReadinessBand; size?: number }) {
  const r = 40
  const c = 2 * Math.PI * r
  const pct = score ?? 0
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label={score != null ? `${score} out of 100` : 'Not assessed'}>
      <circle cx="50" cy="50" r={r} className="stroke-gray-100" strokeWidth="10" fill="none" />
      <circle
        cx="50" cy="50" r={r} fill="none" strokeWidth="10" strokeLinecap="round"
        className={cn(BAND[band].ring, 'transition-all duration-700')}
        strokeDasharray={c} strokeDashoffset={c - (pct / 100) * c}
        transform="rotate(-90 50 50)"
      />
      <text x="50" y="50" textAnchor="middle" dominantBaseline="central" className="fill-gray-900 font-bold" fontSize="24">
        {score ?? '—'}
      </text>
    </svg>
  )
}

/** One role's readiness: the headline, how much of the picture it covers, and
 *  each component with what it was computed from. */
export function ReadinessCard({ data, compact = false }: { data: RoleReadiness; compact?: boolean }) {
  const [open, setOpen] = useState(!compact)
  const band = BAND[data.band]
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4">
      <div className="flex items-center gap-4">
        <ScoreRing score={data.score} band={data.band} />
        <div className="flex-1 min-w-0">
          <p className="text-xs text-gray-500">Readiness for</p>
          <p className="font-semibold text-gray-900 truncate">{data.role}</p>
          <span className={cn('inline-block mt-1 px-2 py-0.5 rounded-full text-xs font-medium', band.bg, band.text)}>
            {band.label}
          </span>
          {data.coverage < 1 && (
            <p className="text-[11px] text-gray-400 mt-1">
              Based on {Math.round(data.coverage * 100)}% of the picture. Practise to unlock the rest.
            </p>
          )}
        </div>
      </div>

      {data.next_actions.length > 0 && (
        <div className="mt-4 space-y-1.5">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Biggest wins next</p>
          {data.next_actions.map((a) => (
            <div key={a.key} className="flex items-start gap-2 text-sm text-gray-700">
              <ArrowRight className="w-4 h-4 text-primary-500 shrink-0 mt-0.5" />
              <span><span className="font-medium">{a.label}:</span> {a.action}</span>
            </div>
          ))}
        </div>
      )}

      <button
        onClick={() => setOpen(!open)}
        className="mt-4 flex items-center gap-1 text-xs font-medium text-primary-600 hover:text-primary-700"
      >
        {open ? 'Hide' : 'Show'} breakdown
        <ChevronDown className={cn('w-3.5 h-3.5 transition-transform', open && 'rotate-180')} />
      </button>

      {open && (
        <div className="mt-3 space-y-3">
          {data.components.map((c) => (
            <div key={c.key}>
              <div className="flex items-center justify-between text-xs mb-1">
                <span className="font-medium text-gray-700">
                  {c.label} <span className="text-gray-400 font-normal">· {c.weight}%</span>
                </span>
                {c.score == null ? (
                  <span className="flex items-center gap-1 text-gray-400"><CircleDashed className="w-3 h-3" />Not assessed yet</span>
                ) : (
                  <span className="font-semibold text-gray-900">{c.score}</span>
                )}
              </div>
              <div className="h-1.5 rounded-full bg-gray-100 overflow-hidden">
                {c.score != null && (
                  <div
                    className={cn('h-full rounded-full', c.score >= 75 ? 'bg-green-500' : c.score >= 55 ? 'bg-amber-500' : 'bg-orange-500')}
                    style={{ width: `${c.score}%` }}
                  />
                )}
              </div>
              <p className="text-[11px] text-gray-400 mt-1">{c.evidence}</p>
            </div>
          ))}
          {data.missing_skills.length > 0 && (
            <div className="pt-1">
              <p className="text-xs font-medium text-gray-600 mb-1">Missing skill areas</p>
              <div className="flex flex-wrap gap-1.5">
                {data.missing_skills.map((s) => (
                  <span key={s} className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 text-[11px]">{s}</span>
                ))}
              </div>
            </div>
          )}
          {data.requirements_source && (
            <p className="text-[11px] text-gray-400">Skills compared against {data.requirements_source}.</p>
          )}
        </div>
      )}
    </div>
  )
}

export function Thinking({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 text-gray-400 py-8 justify-center text-sm">
      <Sparkles className="w-4 h-4 animate-pulse" />
      {text}
    </div>
  )
}

export function ErrorNote({ text }: { text: string }) {
  return <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-lg text-red-600 text-sm">{text}</div>
}
