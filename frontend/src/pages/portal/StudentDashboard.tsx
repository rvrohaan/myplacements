import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageSquare, FileText, Target, Briefcase, Award, AlertTriangle, Sparkles, ArrowRight, Compass, CalendarCheck, Flame, ListChecks, SquareUser, Crosshair } from 'lucide-react'
import { useAuthStore } from '@/store/authStore'
import api from '@/lib/api'
import type { RoleReadiness, Student, TodayView } from '@/types'
import { cn, STATUS_COLORS } from '@/lib/utils'
import { useDriveAlerts } from '@/store/driveAlerts'
import ResumeCard from './ResumeCard'
import MySkillsCard from './MySkillsCard'
import { ReadinessCard } from './coach-ui'

const QUICK_LINKS = [
  { to: '/portal/career', label: 'Which careers suit me?', icon: Compass, desc: 'Target roles, AI suggestions, readiness' },
  { to: '/portal/applications', label: 'Track my applications', icon: ListChecks, desc: 'Applied to offer, and recovery plans' },
  { to: '/portal/passport', label: 'Share my placement passport', icon: SquareUser, desc: 'A verified profile link and QR for recruiters' },
  { to: '/portal/practice', label: 'Practice interview & exam', icon: MessageSquare, desc: 'Answer mock questions and get marked' },
  { to: '/portal/skills', label: 'See my skill gaps', icon: Target, desc: 'Personalised improvement plan' },
  { to: '/portal/resume', label: 'Review my resume', icon: FileText, desc: 'AI feedback on your profile' },
  { to: '/portal/drives', label: 'Browse jobs & drives', icon: Briefcase, desc: 'Apply to eligible drives' },
]

// A student with no college has no drives or applications to track; openings
// from the web and employer targeting take their place.
const COLLEGE_ONLY = new Set(['/portal/applications', '/portal/drives'])
const INDEPENDENT_LINKS = [
  ...QUICK_LINKS.filter((l) => !COLLEGE_ONLY.has(l.to)),
  { to: '/portal/openings', label: 'Find job openings', icon: Briefcase, desc: 'Fresher jobs and internships found this month' },
  { to: '/portal/employers', label: 'Target an employer', icon: Crosshair, desc: 'What a company asks for, and your gaps' },
]

export default function StudentDashboard() {
  const [student, setStudent] = useState<Student | null>(null)
  const [loading, setLoading] = useState(true)
  const [roleReadiness, setRoleReadiness] = useState<RoleReadiness | null>(null)
  const [today, setToday] = useState<TodayView | null>(null)
  const newDrives = useDriveAlerts((s) => s.newCount)
  const independent = !useAuthStore((s) => s.user?.college_id)

  useEffect(() => {
    api.get('/portal/me').then((r) => setStudent(r.data)).finally(() => setLoading(false))
    // Coach panels are extras: if they fail the dashboard still renders.
    api.get('/portal/me/readiness').then((r) => setRoleReadiness(r.data.roles[0] ?? null)).catch(() => {})
    api.get<TodayView>('/portal/me/today').then((r) => setToday(r.data)).catch(() => {})
  }, [])

  if (loading) return <div className="text-center py-20 text-gray-400">Loading...</div>
  if (!student) return <div className="text-center py-20 text-gray-500">Profile not found</div>

  const readiness = student.readiness_score != null ? Math.round(student.readiness_score) : null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Hi, {student.full_name?.split(' ')[0] || student.roll_number} 👋</h1>
        <p className="text-sm text-gray-500">
          {[student.programme, student.branch, student.roll_number, `Batch ${student.batch_year}`].filter(Boolean).join(' · ')}
        </p>
      </div>

      {newDrives > 0 && (
        <Link
          to="/portal/drives"
          className="flex items-center gap-3 px-4 py-3 bg-primary-50 border border-primary-200 rounded-xl hover:bg-primary-100 transition"
        >
          <Sparkles className="w-5 h-5 text-primary-600 shrink-0" />
          <span className="text-sm font-medium text-primary-800 flex-1">
            {newDrives} new {newDrives === 1 ? 'drive is' : 'drives are'} open for you to apply
          </span>
          <ArrowRight className="w-4 h-4 text-primary-600" />
        </Link>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {roleReadiness ? (
          <ReadinessCard data={roleReadiness} compact />
        ) : (
          <Link to="/portal/career" className="flex flex-col justify-center gap-2 bg-white rounded-xl border border-dashed border-primary-300 p-5 hover:bg-primary-50/40">
            <Compass className="w-6 h-6 text-primary-600" />
            <p className="font-medium text-gray-900">Set your target role</p>
            <p className="text-sm text-gray-500">See how ready you are for it, out of 100, and what to improve first.</p>
          </Link>
        )}
        <TodayPanel today={today} />
      </div>

      {/* The college's record of the student - none exists without a college. */}
      {!independent && (
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard
          label="Profile score"
          value={readiness != null ? `${readiness}` : '—'}
          suffix={readiness != null ? '/100' : ''}
          icon={<Award className="w-4 h-4" />}
        />
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <p className="text-xs text-gray-500 mb-1">Risk level</p>
          <span className={cn('px-2 py-0.5 rounded-full text-xs font-medium capitalize', STATUS_COLORS[student.risk_category])}>
            {student.risk_category}
          </span>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <p className="text-xs text-gray-500 mb-1">Placement</p>
          <span className={cn('px-2 py-0.5 rounded-full text-xs font-medium capitalize', STATUS_COLORS[student.placement_status])}>
            {student.placement_status.replace('_', ' ')}
          </span>
        </div>
        <StatCard label="CGPA" value={student.cgpa != null ? `${student.cgpa}` : '—'} />
      </div>
      )}

      {student.backlogs > 0 && (
        <div className="flex items-center gap-2 px-4 py-3 bg-amber-50 border border-amber-200 rounded-lg text-amber-700 text-sm">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          You have {student.backlogs} active backlog{student.backlogs > 1 ? 's' : ''} — clearing these widens the drives you're eligible for.
        </div>
      )}

      <div>
        <h2 className="text-sm font-semibold text-gray-700 mb-3">What do you want to do?</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {(independent ? INDEPENDENT_LINKS : QUICK_LINKS).map(({ to, label, icon: Icon, desc }) => (
            <Link
              key={to}
              to={to}
              className="flex items-start gap-3 bg-white rounded-xl border border-gray-200 p-4 hover:border-primary-300 hover:shadow-sm transition"
            >
              <div className="w-9 h-9 rounded-lg bg-primary-50 text-primary-600 flex items-center justify-center shrink-0">
                <Icon className="w-5 h-5" />
              </div>
              <div>
                <p className="font-medium text-gray-900 text-sm">{label}</p>
                <p className="text-xs text-gray-500">{desc}</p>
              </div>
            </Link>
          ))}
        </div>
      </div>

      <ResumeCard resumeUrl={student.resume_url} onUploaded={setStudent} />

      <MySkillsCard onSaved={setStudent} />
    </div>
  )
}

function StatCard({ label, value, suffix, icon }: { label: string; value: string; suffix?: string; icon?: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4">
      <p className="text-xs text-gray-500 mb-1 flex items-center gap-1">{icon}{label}</p>
      <p className="text-2xl font-bold text-gray-900">
        {value}
        {suffix && <span className="text-sm font-normal text-gray-400">{suffix}</span>}
      </p>
    </div>
  )
}

function TodayPanel({ today }: { today: TodayView | null }) {
  const done = today?.tasks.filter((t) => t.done).length ?? 0
  return (
    <Link to="/portal/plan" className="flex flex-col gap-3 bg-gradient-to-br from-primary-50 to-white rounded-xl border border-primary-200 p-4 hover:shadow-sm transition">
      <div className="flex items-center justify-between">
        <p className="flex items-center gap-1.5 font-semibold text-gray-900"><CalendarCheck className="w-4 h-4 text-primary-600" />Today</p>
        {today && today.streak > 0 && (
          <span className="flex items-center gap-1 text-sm font-semibold text-orange-600"><Flame className="w-4 h-4" />{today.streak}</span>
        )}
      </div>
      {today?.reassessments_due && today.reassessments_due.length > 0 && (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
          {today.reassessments_due.some((r) => r.overdue) ? 'Overdue' : 'Due soon'}:{' '}
          {today.reassessments_due.length === 1
            ? `retake ${today.reassessments_due[0].kind === 'recovery' ? 'your company test' : today.reassessments_due[0].topic}`
            : `${today.reassessments_due.length} retakes`}{' '}
          — see Progress
        </p>
      )}
      {today?.tech_news && today.tech_news.length > 0 && (
        <p className="text-sm text-primary-800 bg-primary-50 border border-primary-100 rounded-lg px-2.5 py-1.5">
          New at {today.tech_news[0].company}: {today.tech_news[0].title}
          {today.tech_news.length > 1 && ` (+${today.tech_news.length - 1} more)`} — <Link to="/portal/tech-news" className="underline">see MyTechRadar</Link>
        </p>
      )}
      {!today?.has_plan ? (
        <p className="text-sm text-gray-500">Get a 30-day plan built around your weak spots. A short session every day.</p>
      ) : today.tasks.length === 0 ? (
        <p className="text-sm text-gray-500">Plan complete. Start a new one to keep your momentum.</p>
      ) : (
        <>
          <p className="text-sm text-gray-600">{done} of {today.tasks.length} tasks done · {today.minutes} min</p>
          <ul className="space-y-1">
            {today.tasks.slice(0, 4).map((t) => (
              <li key={`${t.plan_id}-${t.id}`} className={cn('text-sm truncate', t.done ? 'text-gray-400 line-through' : 'text-gray-700')}>• {t.title}</li>
            ))}
          </ul>
        </>
      )}
      <span className="mt-auto text-xs font-medium text-primary-600 flex items-center gap-1">Open my plan <ArrowRight className="w-3.5 h-3.5" /></span>
    </Link>
  )
}
