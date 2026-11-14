import { useState } from 'react'
import { Building2, GraduationCap, Linkedin, Star, Clock, MessageCircle, Trash2 } from 'lucide-react'
import type { MentorKind, MentorProfile, MentorQuestionItem, SessionStatus } from '@/types'
import { cn, formatDateTime, timeAgo } from '@/lib/utils'

/** Shared by the student portal, the mentor workspace and the staff roster. */

export const KIND_LABEL: Record<MentorKind, string> = {
  alumni: 'Alumni',
  industry: 'Industry mentor',
  senior: 'Placed senior',
  faculty: 'Faculty adviser',
}

const KIND_STYLE: Record<MentorKind, string> = {
  alumni: 'bg-indigo-50 text-indigo-700',
  industry: 'bg-sky-50 text-sky-700',
  senior: 'bg-emerald-50 text-emerald-700',
  faculty: 'bg-amber-50 text-amber-700',
}

export function KindBadge({ kind }: { kind: MentorKind }) {
  return <span className={cn('px-2 py-0.5 rounded-full text-[11px] font-medium', KIND_STYLE[kind])}>{KIND_LABEL[kind]}</span>
}

export const SESSION_STATUS: Record<SessionStatus, { label: string; className: string }> = {
  requested: { label: 'Waiting for mentor', className: 'bg-amber-50 text-amber-700' },
  scheduled: { label: 'Scheduled', className: 'bg-blue-50 text-blue-700' },
  completed: { label: 'Completed', className: 'bg-green-50 text-green-700' },
  declined: { label: 'Declined', className: 'bg-gray-100 text-gray-600' },
  cancelled: { label: 'Cancelled', className: 'bg-gray-100 text-gray-500' },
  no_show: { label: 'Missed', className: 'bg-rose-50 text-rose-700' },
}

export function StatusBadge({ status, label }: { status: SessionStatus; label?: string }) {
  const s = SESSION_STATUS[status]
  return <span className={cn('px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap', s.className)}>{label ?? s.label}</span>
}

export function MentorHeader({ m }: { m: MentorProfile }) {
  return (
    <div className="flex items-start gap-3">
      <div className="w-10 h-10 rounded-full bg-gradient-to-br from-primary-500 to-cyan-500 text-white flex items-center justify-center font-semibold shrink-0">
        {(m.name || '?').split(' ').map((p) => p[0]).slice(0, 2).join('')}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 flex-wrap">
          <p className="font-semibold text-gray-900">{m.name}</p>
          <KindBadge kind={m.kind} />
        </div>
        {(m.designation || m.company) && (
          <p className="text-sm text-gray-600 flex items-center gap-1">
            <Building2 className="w-3.5 h-3.5 shrink-0" />
            {[m.designation, m.company].filter(Boolean).join(' at ')}
          </p>
        )}
        <p className="text-xs text-gray-400 flex items-center gap-3 flex-wrap">
          {(m.branch || m.graduation_year) && (
            <span className="flex items-center gap-1"><GraduationCap className="w-3.5 h-3.5" />{[m.branch, m.graduation_year].filter(Boolean).join(' · ')}</span>
          )}
          {m.rating != null && <span className="flex items-center gap-1"><Star className="w-3.5 h-3.5 text-amber-500 fill-amber-400" />{m.rating} · {m.sessions} session{m.sessions === 1 ? '' : 's'}</span>}
          {m.linkedin_url && (
            <a href={m.linkedin_url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-primary-600 hover:underline">
              <Linkedin className="w-3.5 h-3.5" />LinkedIn
            </a>
          )}
        </p>
      </div>
    </div>
  )
}

export function Chips({ items, className }: { items: string[]; className?: string }) {
  if (!items.length) return null
  return (
    <div className={cn('flex flex-wrap gap-1.5', className)}>
      {items.map((x) => <span key={x} className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-600 text-[11px]">{x}</span>)}
    </div>
  )
}

export function SessionWhen({ at, minutes }: { at?: string | null; minutes: number }) {
  if (!at) return null
  return <span className="inline-flex items-center gap-1 text-sm text-gray-700"><Clock className="w-4 h-4 text-primary-600" />{formatDateTime(at)} · {minutes} min</span>
}

/** A question with its answers. `answerSlot` is where a mentor's reply box goes. */
export function QuestionThread({
  q, onDelete, answerSlot, onDeleteAnswer, ownMentorId,
}: {
  q: MentorQuestionItem
  onDelete?: () => void
  answerSlot?: React.ReactNode
  onDeleteAnswer?: (answerId: number) => void
  /** Limit answer deletion to this mentor's own answers. Omit for staff moderation. */
  ownMentorId?: number
}) {
  const [open, setOpen] = useState(q.answers.length > 0 && q.answers.length <= 2)
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium text-gray-900">{q.title}</p>
          <p className="text-[11px] text-gray-400">
            {q.group} · {q.asked_by}{q.mine && ' (you)'} · {timeAgo(q.created_at)}
          </p>
        </div>
        {onDelete && (
          <button onClick={onDelete} aria-label="Delete question" className="p-1 text-gray-300 hover:text-rose-500"><Trash2 className="w-4 h-4" /></button>
        )}
      </div>
      {q.body && <p className="text-sm text-gray-600 whitespace-pre-line">{q.body}</p>}
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 text-xs font-medium text-primary-600 hover:text-primary-700">
        <MessageCircle className="w-3.5 h-3.5" />
        {q.answers.length ? `${q.answers.length} answer${q.answers.length === 1 ? '' : 's'}` : 'No answers yet'}
        {q.answers.length > 0 && (open ? ' · hide' : ' · show')}
      </button>
      {open && q.answers.map((a) => (
        <div key={a.id} className="ml-3 pl-3 border-l-2 border-primary-100 space-y-1">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs text-gray-500">
              <span className="font-medium text-gray-800">{a.mentor?.name}</span>
              {a.mentor && (a.mentor.designation || a.mentor.company) && ` · ${[a.mentor.designation, a.mentor.company].filter(Boolean).join(' at ')}`}
              {' · '}{timeAgo(a.created_at)}
            </p>
            {onDeleteAnswer && (ownMentorId == null || a.mentor?.id === ownMentorId) && (
              <button onClick={() => onDeleteAnswer(a.id)} aria-label="Delete answer" className="p-1 text-gray-300 hover:text-rose-500"><Trash2 className="w-3.5 h-3.5" /></button>
            )}
          </div>
          <p className="text-sm text-gray-700 whitespace-pre-line">{a.body}</p>
        </div>
      ))}
      {answerSlot}
    </div>
  )
}

export const inputClass = 'w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60'
export const primaryBtn = 'inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-60'
export const ghostBtn = 'inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700 disabled:opacity-60'
