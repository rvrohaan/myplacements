import React from 'react'
import { ArrowRight, BadgeCheck, Check, Lock } from 'lucide-react'

// Landing-page spotlight for one audience (universities, students,
// recruiters). Text column + a static product preview,
// mirrored left/right so the two sections alternate.

export interface PortalSpotlightProps {
  id: string
  badge: string
  icon: React.ElementType
  heading: string
  subheading: string
  points: Array<{ title: string; text: string }>
  primary: { text: string; href: string }
  secondary?: { text: string; href: string }
  note?: string
  preview: React.ReactNode
  /** Put the preview on the left on large screens. */
  reverse?: boolean
  className?: string
}

export function PortalSpotlight({
  id,
  badge,
  icon: Icon,
  heading,
  subheading,
  points,
  primary,
  secondary,
  note,
  preview,
  reverse,
  className = '',
}: PortalSpotlightProps) {
  return (
    <section id={id} className={`py-24 ${className}`}>
      <div className="max-w-6xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-2 gap-14 items-center">
        <div className={reverse ? 'lg:order-2' : ''}>
          <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-xs font-medium bg-blue-500/10 border border-blue-300/30 text-blue-100">
            <Icon className="h-3.5 w-3.5" />
            {badge}
          </span>
          <h2 className="mt-5 text-3xl md:text-4xl font-bold tracking-tight text-white">{heading}</h2>
          <p className="mt-4 text-gray-400 max-w-xl">{subheading}</p>

          <ul className="mt-8 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-5">
            {points.map((p) => (
              <li key={p.title} className="flex gap-3">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-blue-500/15 text-sky-300">
                  <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
                </span>
                <div>
                  <p className="text-sm font-semibold text-white">{p.title}</p>
                  <p className="mt-1 text-sm leading-relaxed text-gray-400">{p.text}</p>
                </div>
              </li>
            ))}
          </ul>

          <div className="mt-10 flex flex-wrap items-center gap-3">
            <a
              href={primary.href}
              className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-blue-500 to-cyan-500 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/20 transition hover:from-blue-400 hover:to-cyan-400"
            >
              {primary.text}
              <ArrowRight className="h-4 w-4" />
            </a>
            {secondary && (
              <a
                href={secondary.href}
                className="inline-flex items-center rounded-full border border-white/15 bg-white/5 px-6 py-3 text-sm font-semibold text-white transition hover:border-blue-400/40 hover:bg-white/10"
              >
                {secondary.text}
              </a>
            )}
          </div>
          {note && <p className="mt-4 text-xs text-gray-500">{note}</p>}
        </div>

        <div className={reverse ? 'lg:order-1' : ''}>{preview}</div>
      </div>
    </section>
  )
}

const card = 'rounded-2xl border border-white/10 bg-white/5 p-6 backdrop-blur-sm'

// Illustrative numbers only — this is a picture of the product, not live data.
const READINESS = [
  { label: 'Technical', value: 78 },
  { label: 'Aptitude', value: 64 },
  { label: 'Communication', value: 71 },
  { label: 'Interview', value: 58 },
]

export function StudentPreview() {
  return (
    <div className="relative">
      <div className="absolute -inset-4 rounded-3xl bg-gradient-to-tr from-blue-500/20 to-cyan-400/10 blur-2xl" aria-hidden />
      <div className={`relative ${card}`}>
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs uppercase tracking-wider text-gray-500">Role readiness</p>
            <p className="mt-1 text-sm font-medium text-white">Software Developer</p>
          </div>
          <div className="text-right">
            <p className="text-3xl font-bold text-white">69<span className="text-base text-gray-500">/100</span></p>
          </div>
        </div>
        <div className="mt-6 space-y-3">
          {READINESS.map((r) => (
            <div key={r.label}>
              <div className="flex justify-between text-xs text-gray-400">
                <span>{r.label}</span>
                <span>{r.value}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-white/10">
                <div className="h-1.5 rounded-full bg-gradient-to-r from-blue-500 to-cyan-400" style={{ width: `${r.value}%` }} />
              </div>
            </div>
          ))}
        </div>
        <div className="mt-6 rounded-xl border border-white/10 bg-black/30 p-4">
          <p className="text-xs uppercase tracking-wider text-gray-500">Today · Day 12 of 30</p>
          <p className="mt-1 text-sm text-white">Practise 3 behavioural answers out loud, then one timed aptitude set.</p>
        </div>
      </div>
    </div>
  )
}

// Mirrors the real search card (pages/talent/TalentSearch.tsx): branch, then
// "Graduating <year> · <college>", or "Independent" for students with no
// college. College names here are made up for illustration.
const CANDIDATES = [
  { branch: 'B.Tech, CSE', year: 2026, college: 'Vidyanagar Institute of Technology', skills: ['React', 'Node.js', 'SQL'], trust: 'Verified', verified: true },
  { branch: 'B.Tech, IT', year: 2026, college: 'Kaveri College of Engineering', skills: ['React', 'SQL', 'AWS'], trust: 'College-confirmed', verified: true },
  { branch: 'B.Sc, Computer Science', year: 2027, college: null, skills: ['SQL', 'Python'], trust: 'Self-reported', verified: false },
]

export function RecruiterPreview() {
  return (
    <div className="relative">
      <div className="absolute -inset-4 rounded-3xl bg-gradient-to-tr from-cyan-400/10 to-blue-500/20 blur-2xl" aria-hidden />
      <div className={`relative ${card}`}>
        <div className="rounded-xl border border-white/10 bg-black/30 px-4 py-3 text-sm text-gray-400">
          Skills: <span className="text-white">React, SQL</span>
        </div>
        <div className="mt-4 space-y-3">
          {CANDIDATES.map((c) => (
            <div key={c.branch} className="flex items-center justify-between gap-4 rounded-xl border border-white/10 bg-white/[0.03] p-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-sm font-medium text-white">
                  <Lock className="h-3.5 w-3.5 text-gray-500" />
                  <span className="truncate">{c.branch}</span>
                  {c.verified && <BadgeCheck className="h-4 w-4 shrink-0 text-sky-300" aria-label="Verified skills" />}
                </div>
                <p className="mt-0.5 truncate text-xs text-gray-400">
                  Graduating {c.year} · {c.college ?? 'Independent'}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {c.skills.map((s) => (
                    <span key={s} className="rounded-md bg-blue-500/10 px-2 py-0.5 text-xs text-blue-100">{s}</span>
                  ))}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <p className="text-xs text-gray-500">Skills</p>
                <p className="text-sm font-medium text-white">{c.trust}</p>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-4 flex items-center gap-1.5 text-xs text-gray-500">
          <Lock className="h-3.5 w-3.5" /> Name and contact appear once you open a profile.
        </p>
      </div>
    </div>
  )
}

// Illustrative numbers only, like the previews above.
const CELL = [
  { label: 'Students placed', value: '412', sub: 'of 560 eligible' },
  { label: 'Companies this season', value: '87', sub: '23 new' },
  { label: 'Drives this month', value: '14', sub: '3 this week' },
]
const BRANCHES = [
  { label: 'CSE', value: 84 },
  { label: 'ECE', value: 71 },
  { label: 'Mechanical', value: 52 },
]

export function UniversityPreview() {
  return (
    <div className="relative">
      <div className="absolute -inset-4 rounded-3xl bg-gradient-to-tr from-blue-500/20 to-cyan-400/10 blur-2xl" aria-hidden />
      <div className={`relative ${card}`}>
        <p className="text-xs uppercase tracking-wider text-gray-500">Placement cell · 2026-27 season</p>
        <div className="mt-4 grid grid-cols-3 gap-3">
          {CELL.map((c) => (
            <div key={c.label} className="rounded-xl border border-white/10 bg-black/30 p-3">
              <p className="text-2xl font-bold text-white">{c.value}</p>
              <p className="mt-0.5 text-xs text-gray-400">{c.label}</p>
              <p className="text-[11px] text-gray-500">{c.sub}</p>
            </div>
          ))}
        </div>
        <p className="mt-6 text-xs uppercase tracking-wider text-gray-500">Placed by branch</p>
        <div className="mt-3 space-y-3">
          {BRANCHES.map((b) => (
            <div key={b.label}>
              <div className="flex justify-between text-xs text-gray-400">
                <span>{b.label}</span>
                <span>{b.value}%</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-white/10">
                <div className="h-1.5 rounded-full bg-gradient-to-r from-blue-500 to-cyan-400" style={{ width: `${b.value}%` }} />
              </div>
            </div>
          ))}
        </div>
        <div className="mt-6 rounded-xl border border-white/10 bg-black/30 p-4">
          <p className="text-xs uppercase tracking-wider text-gray-500">AI suggestion</p>
          <p className="mt-1 text-sm text-white">38 final-year students are below the readiness bar for next week’s drives. Assign them the aptitude module.</p>
        </div>
      </div>
    </div>
  )
}


// Illustrative only, like the previews above: the roles, companies and counts
// are invented to show the shape of the student's jobs feed and tracker.
const OPENINGS = [
  {
    role: 'Software Engineer Intern',
    meta: 'Bengaluru · Internship · 6 months',
    tag: 'Matches your branch',
  },
  {
    role: 'Graduate Trainee, Analytics',
    meta: 'Hyderabad · Full-time · 2027 batch',
    tag: 'New today',
  },
  {
    role: 'Campus drive · Frontend',
    meta: 'On campus · 18 Dec · CSE, IT',
    tag: 'You are eligible',
  },
]
const TRACKER = [
  { label: 'Applied', value: '9' },
  { label: 'In process', value: '3' },
  { label: 'Offers', value: '1' },
]

export function JobsPreview() {
  return (
    <div className="relative">
      <div className="absolute -inset-4 rounded-3xl bg-gradient-to-tr from-cyan-400/10 to-blue-500/20 blur-2xl" aria-hidden />
      <div className={`relative ${card}`}>
        <div className="flex items-center justify-between">
          <p className="text-xs uppercase tracking-wider text-gray-500">Openings for you</p>
          <span className="rounded-md bg-blue-500/10 px-2 py-0.5 text-xs text-blue-100">B.Tech CSE · 2027</span>
        </div>
        <div className="mt-4 space-y-3">
          {OPENINGS.map((o) => (
            <div key={o.role} className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-white">{o.role}</p>
                  <p className="mt-0.5 truncate text-xs text-gray-400">{o.meta}</p>
                </div>
                <span className="shrink-0 rounded-md bg-sky-400/10 px-2 py-0.5 text-[11px] text-sky-300">{o.tag}</span>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-6 grid grid-cols-3 gap-3">
          {TRACKER.map((t) => (
            <div key={t.label} className="rounded-xl border border-white/10 bg-black/30 p-3 text-center">
              <p className="text-2xl font-bold text-white">{t.value}</p>
              <p className="mt-0.5 text-xs text-gray-400">{t.label}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
