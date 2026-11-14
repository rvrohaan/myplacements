import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  BookOpen, ArrowLeft, CheckCircle2, XCircle, Sparkles, ClipboardList, MessageSquare,
  Building2, Briefcase, ListOrdered, Brain, Calculator, Users, CalendarDays,
} from 'lucide-react'
import { StudentTechRadar } from '@/components/TechRadarList'
import api from '@/lib/api'
import type { PrepKitView } from '@/types'
import { formatCTC, formatDate } from '@/lib/utils'
import { apiError, ErrorNote, ReadinessCard, Thinking } from './coach-ui'

export default function PrepKit() {
  const { id } = useParams()
  const [view, setView] = useState<PrepKitView | null>(null)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<PrepKitView>(`/portal/me/drives/${id}/kit`)
      .then((r) => setView(r.data))
      .catch((err) => setError(apiError(err, 'Could not load this drive.')))
  }, [id])

  const generate = async () => {
    setGenerating(true)
    setError('')
    try {
      const { data } = await api.post<PrepKitView>(`/portal/me/drives/${id}/kit`)
      setView(data)
    } catch (err) {
      setError(apiError(err, 'Could not build the prep kit. Please try again.'))
    } finally {
      setGenerating(false)
    }
  }

  if (!view) return error ? <ErrorNote text={error} /> : <div className="text-center py-20 text-gray-400">Loading...</div>

  const { drive, kit } = view
  const eligible = view.eligibility.every((e) => e.ok)
  const practice = (mode: 'exam' | 'interview') =>
    `/portal/practice?mode=${mode}&company=${drive.company_id}&role=${encodeURIComponent(drive.job_role)}`

  return (
    <div className="space-y-6">
      <Link to="/portal/drives" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800">
        <ArrowLeft className="w-4 h-4" /> Jobs & Drives
      </Link>

      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <BookOpen className="w-6 h-6 text-primary-600" /> {drive.company_name}: {drive.job_role}
        </h1>
        <p className="text-sm text-gray-500">
          {drive.drive_date ? `Drive on ${formatDate(drive.drive_date)}` : 'Date to be announced'}
          {drive.mode && ` · ${drive.mode}`}{drive.location && ` · ${drive.location}`}
          {drive.ctc_offered != null && ` · ${formatCTC(drive.ctc_offered)}`}
          {view.applied && ' · you have applied'}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-gray-800">Eligibility</h2>
          <ul className="space-y-2">
            {view.eligibility.map((e) => (
              <li key={e.label} className="flex items-start gap-2 text-sm">
                {e.ok ? <CheckCircle2 className="w-4 h-4 text-green-500 shrink-0 mt-0.5" /> : <XCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />}
                <span className="flex-1 text-gray-700">{e.label}</span>
                <span className="text-xs text-gray-400">{e.detail}</span>
              </li>
            ))}
          </ul>
          <p className={eligible ? 'text-sm font-medium text-green-700' : 'text-sm font-medium text-rose-700'}>
            {eligible ? 'You meet the stated criteria.' : 'You don’t meet every criterion yet.'}
          </p>
          <div className="flex flex-wrap gap-2 pt-1">
            <Link to={practice('exam')} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:border-primary-300 text-sm">
              <ClipboardList className="w-4 h-4 text-primary-600" /> Mock company test
            </Link>
            <Link to={practice('interview')} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:border-primary-300 text-sm">
              <MessageSquare className="w-4 h-4 text-primary-600" /> Mock interview
            </Link>
          </div>
        </section>
        <ReadinessCard data={view.readiness} compact />
      </div>

      {error && <ErrorNote text={error} />}

      {!kit ? (
        <section className="bg-white rounded-xl border border-dashed border-primary-300 p-6 text-center space-y-3">
          <p className="text-sm text-gray-600">
            Get the company-specific kit: recruitment stages, interview patterns, topics to revise, likely HR
            questions and a final three-day schedule.
          </p>
          {generating ? (
            <Thinking text={`Researching how ${drive.company_name} hires...`} />
          ) : (
            <button onClick={generate} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
              <Sparkles className="w-4 h-4" /> Build the prep kit
            </button>
          )}
        </section>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {kit.company_profile && <Block icon={Building2} title="The company"><p>{kit.company_profile}</p></Block>}
            {kit.role_profile && <Block icon={Briefcase} title="The role"><p>{kit.role_profile}</p></Block>}
          </div>
          {!!kit.stages?.length && (
            <Block icon={ListOrdered} title="Recruitment stages">
              <ol className="space-y-2">
                {kit.stages.map((s, i) => (
                  <li key={s.name} className="flex gap-3">
                    <span className="w-6 h-6 rounded-full bg-primary-50 text-primary-700 text-xs font-semibold flex items-center justify-center shrink-0">{i + 1}</span>
                    <div><p className="font-medium text-gray-800">{s.name}</p><p className="text-gray-500">{s.what_to_expect}</p></div>
                  </li>
                ))}
              </ol>
            </Block>
          )}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {!!kit.technical_topics?.length && <Block icon={Brain} title="Technical topics"><Bullets items={kit.technical_topics} /></Block>}
            {!!kit.aptitude_areas?.length && <Block icon={Calculator} title="Aptitude areas"><Bullets items={kit.aptitude_areas} /></Block>}
            {!!kit.interview_patterns?.length && <Block icon={Users} title="How they interview"><Bullets items={kit.interview_patterns} /></Block>}
          </div>
          {!!kit.hr_questions?.length && (
            <Block icon={MessageSquare} title="Likely HR questions">
              <Bullets items={kit.hr_questions} />
              <Link to={practice('interview')} className="inline-block mt-2 text-primary-600 hover:underline">Practise answering with feedback →</Link>
            </Block>
          )}
          {!!kit.final_three_days?.length && (
            <Block icon={CalendarDays} title="Your final three days">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {kit.final_three_days.map((d) => (
                  <div key={d.day} className="rounded-lg bg-gray-50 p-3">
                    <p className="text-xs font-semibold text-gray-500 mb-1">{d.day === 3 ? 'Day before' : `Day ${d.day}`}</p>
                    <Bullets items={d.tasks} />
                  </div>
                ))}
              </div>
            </Block>
          )}
          <p className="text-[11px] text-gray-400">AI-prepared from the drive details and general knowledge of this company. Treat it as a guide, not the official process.</p>
        </div>
      )}
      <StudentTechRadar companyId={drive.company_id} />
    </div>
  )
}

function Block({ icon: Icon, title, children }: { icon: typeof Brain; title: string; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 text-sm text-gray-700">
      <h2 className="flex items-center gap-1.5 text-sm font-semibold text-gray-800 mb-2"><Icon className="w-4 h-4 text-primary-600" />{title}</h2>
      {children}
    </section>
  )
}

function Bullets({ items }: { items: string[] }) {
  return <ul className="list-disc pl-4 space-y-1">{items.map((x) => <li key={x}>{x}</li>)}</ul>
}
