import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle, BadgeCheck, BookOpen, Briefcase, CalendarCheck, Check, ClipboardList, Crosshair,
  ExternalLink, FolderGit2, RotateCcw, ShieldCheck, Target, UserRound, X,
} from 'lucide-react'
import { StudentTechRadar } from '@/components/TechRadarList'
import api from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import type { CareerProfile, EmployerGap, EmployerOption } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, BAND, ErrorNote, ScoreRing } from './coach-ui'
import HiringPatterns from './HiringPatterns'

/**
 * Reverse placement engineering: pick an employer and one of its roles, see
 * what it asks for, what you can already show, the gaps, and the next steps in
 * order - then make it a target or build a plan around it.
 */

const OTHER = 'other'
const MAX_TARGETS = 3

const STEP_ICON = {
  eligibility: AlertTriangle, learn: BookOpen, project: FolderGit2, verify: ShieldCheck,
  retake: RotateCcw, paper: ClipboardList, drive: CalendarCheck,
} as const

function lpa(min: number | null, max: number | null): string | null {
  if (min == null && max == null) return null
  if (min != null && max != null && min !== max) return `₹${min}–${max} LPA`
  return `₹${min ?? max} LPA`
}

export default function TargetEmployer() {
  const toast = useToast()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [options, setOptions] = useState<EmployerOption[] | null>(null)
  const [companyId, setCompanyId] = useState(params.get('company') ?? '')
  const [roleId, setRoleId] = useState(params.get('role') ?? '')
  const [typed, setTyped] = useState(params.get('job_role') ?? '')
  const [gap, setGap] = useState<EmployerGap | null>(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState<'target' | 'plan' | null>(null)
  const [error, setError] = useState('')
  // A student with no college has no employers on anyone's books, so they type
  // the company in; the analysis then works from the competency framework.
  const independent = !useAuthStore((s) => s.user?.college_id)
  const [companyName, setCompanyName] = useState(params.get('company_name') ?? '')

  useEffect(() => {
    if (independent) { setOptions([]); return }
    api.get<EmployerOption[]>('/portal/me/employers')
      .then((r) => setOptions(r.data))
      .catch((e) => setError(apiError(e, 'Could not load the employers.')))
  }, [independent])

  const company = options?.find((o) => String(o.id) === companyId)

  // When the company changes, default to its first role, or a typed one if it has none.
  useEffect(() => {
    if (!company) return
    if (!company.roles.some((r) => String(r.id) === roleId) && roleId !== OTHER) {
      setRoleId(company.roles[0] ? String(company.roles[0].id) : OTHER)
    }
  }, [company]) // eslint-disable-line react-hooks/exhaustive-deps

  const analyseTyped = async () => {
    if (companyName.trim().length < 2) { setError('Type the company’s name.'); return }
    if (typed.trim().length < 2) { setError('Type the role you want there.'); return }
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get<EmployerGap>('/portal/me/employers/typed', {
        params: { company_name: companyName.trim(), job_role: typed.trim() },
      })
      setGap(data)
      setParams({ company_name: companyName.trim(), job_role: typed.trim() }, { replace: true })
    } catch (e) {
      setError(apiError(e, 'Could not work that out. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  const analyse = async () => {
    if (independent) return analyseTyped()
    if (!companyId) { setError('Pick an employer.'); return }
    if (roleId === OTHER && typed.trim().length < 2) { setError('Type the role you want there.'); return }
    setLoading(true)
    setError('')
    try {
      const query = roleId && roleId !== OTHER ? { role_id: roleId } : { job_role: typed.trim() }
      const { data } = await api.get<EmployerGap>(`/portal/me/employers/${companyId}`, { params: query })
      setGap(data)
      setParams({ company: companyId, ...(roleId !== OTHER ? { role: roleId } : { role: OTHER, job_role: typed.trim() }) }, { replace: true })
    } catch (e) {
      setError(apiError(e, 'Could not work that out. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  // Deep link (?company=&role=, or ?company_name=&job_role=) - analyse straight away.
  // A link naming only the company (the company directory's) just preselects it:
  // the student still has to say which role.
  useEffect(() => {
    if (options && !gap && ((params.get('company') && params.get('role')) || (independent && params.get('company_name') && params.get('job_role')))) analyse()
  }, [options]) // eslint-disable-line react-hooks/exhaustive-deps

  // Which analysis is already one of the student's targets, so the button can
  // say so rather than looking as if nothing happened.
  const [targeted, setTargeted] = useState<string | null>(null)
  const gapKey = gap ? `${gap.company.id ?? gap.company.name.toLowerCase()}|${gap.role.title.toLowerCase()}` : null
  const sameTarget = (t: CareerProfile['targets'][number]) => !!gap && t.role.toLowerCase() === gap.role.title.toLowerCase()
    && (gap.company.id ? t.company_id === gap.company.id
      : !t.company_id && (t.company ?? '').toLowerCase() === gap.company.name.toLowerCase())

  const makeTarget = async () => {
    if (!gap) return
    setBusy('target')
    try {
      const { data: profile } = await api.get<CareerProfile>('/portal/me/career')
      if (profile.targets.some(sameTarget)) {
        setTargeted(gapKey)
        toast.info('Already one of your targets')
        return
      }
      if (profile.targets.length >= MAX_TARGETS) { toast.info(`You can focus on up to ${MAX_TARGETS} targets. Remove one on the Career page first.`); return }
      // An employer on the college's books is tied by id; a typed one by name.
      const target = gap.company.id
        ? { role: gap.role.title, skills: [], company_id: gap.company.id, role_id: gap.role.id ?? undefined }
        : { role: gap.role.title, skills: [], company: gap.company.name }
      await api.put('/portal/me/career', { targets: [...profile.targets, target] })
      setTargeted(gapKey)
      toast.success(`${gap.role.title} at ${gap.company.name} is now a target`)
    } catch (e) {
      toast.error(apiError(e, 'Could not save the target.'))
    } finally {
      setBusy(null)
    }
  }

  const buildPlan = async () => {
    if (!gap) return
    setBusy('plan')
    try {
      await api.post('/portal/me/plan', gap.company.id
        ? { company_id: gap.company.id, role_id: gap.role.id, role: gap.role.id ? undefined : gap.role.title }
        : { role: gap.role.title })
      toast.success(`Your 30-day plan for ${gap.company.name} is ready`)
      navigate('/portal/plan')
    } catch (e) {
      toast.error(apiError(e, 'Could not build the plan.'))
    } finally {
      setBusy(null)
    }
  }

  if (error && !options) return <ErrorNote text={error} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Target an employer</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Start from where you want to work. Pick a company and role to see what it asks for, what you can already
          show, and what to do next.
        </p>
      </div>

      {independent ? (
        <form onSubmit={(e) => { e.preventDefault(); analyse() }}
          className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Company</span>
            <input value={companyName} onChange={(e) => { setCompanyName(e.target.value); setGap(null); setError('') }}
              maxLength={120} className={inputClass} placeholder="e.g. Zomato" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Role</span>
            <input value={typed} onChange={(e) => { setTyped(e.target.value); setGap(null) }}
              maxLength={80} className={inputClass} placeholder="e.g. Data Analyst" />
          </label>
          <button type="submit" disabled={loading} className={primaryBtn}>
            <Crosshair className="w-4 h-4" />{loading ? 'Working it out…' : 'Show me the gap'}
          </button>
        </form>
      ) : (
      <div className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Employer</span>
          <select value={companyId} onChange={(e) => { setCompanyId(e.target.value); setGap(null); setError('') }} className={inputClass} disabled={!options}>
            <option value="">{options ? 'Choose a company' : 'Loading…'}</option>
            {options?.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Role</span>
          <select value={roleId} onChange={(e) => { setRoleId(e.target.value); setGap(null) }} className={inputClass} disabled={!company}>
            {company?.roles.map((r) => (
              <option key={r.id} value={r.id}>{r.title}{lpa(r.ctc_min, r.ctc_max) ? ` · ${lpa(r.ctc_min, r.ctc_max)}` : ''}</option>
            ))}
            <option value={OTHER}>Another role — I'll type it</option>
          </select>
        </label>
        <button onClick={analyse} disabled={loading || !companyId} className={primaryBtn}>
          <Crosshair className="w-4 h-4" />{loading ? 'Working it out…' : 'Show me the gap'}
        </button>
        {roleId === OTHER && company && (
          <label className="block sm:col-span-3">
            <span className="block text-xs font-medium text-gray-500 mb-1">Role you want at {company.name}</span>
            <input value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={80} className={inputClass}
              placeholder="e.g. Data Analyst" onKeyDown={(e) => { if (e.key === 'Enter') analyse() }} />
          </label>
        )}
      </div>
      )}

      {error && options && <ErrorNote text={error} />}
      {gap && <GapView gap={gap} busy={busy} targeted={targeted === gapKey} onTarget={makeTarget} onPlan={buildPlan} />}
    </div>
  )
}

function GapView({ gap, busy, targeted, onTarget, onPlan }: {
  gap: EmployerGap; busy: 'target' | 'plan' | null; targeted: boolean; onTarget: () => void; onPlan: () => void
}) {
  const band = BAND[gap.readiness.band]
  const pay = lpa(gap.role.ctc_min, gap.role.ctc_max)
  const practice = `/portal/practice?${new URLSearchParams(gap.company.id
    ? { mode: 'exam', company: String(gap.company.id), role: gap.role.title }
    : { mode: 'exam', company_name: gap.company.name, role: gap.role.title })}`
  return (
    <div className="space-y-4">
      <section className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col sm:flex-row sm:items-center gap-4">
        <ScoreRing score={gap.readiness.score} band={gap.readiness.band} />
        <div className="min-w-0 flex-1">
          <p className="text-xs text-gray-500">{gap.company.name}{gap.company.sector && ` · ${gap.company.sector}`}{gap.company.location && ` · ${gap.company.location}`}</p>
          <h2 className="text-lg font-semibold text-gray-900">{gap.role.title}{pay && <span className="text-sm font-normal text-gray-500"> · {pay}</span>}</h2>
          <p className={cn('text-sm font-medium', band.text)}>{band.label}</p>
          <p className="text-xs text-gray-400 mt-0.5">Requirements from {gap.requirements_source}</p>
          {gap.role.posting_url && (
            <a href={gap.role.posting_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-primary-600 hover:underline mt-1">
              <ExternalLink className="w-3 h-3" />Official posting
            </a>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {targeted ? (
            <Link to="/portal/career" className={cn(ghostBtn, 'text-green-700 border-green-200 bg-green-50 hover:bg-green-100')}>
              <Check className="w-4 h-4" />Your target · view
            </Link>
          ) : (
            <button onClick={onTarget} disabled={!!busy} className={ghostBtn}><Target className="w-4 h-4" />{busy === 'target' ? 'Saving…' : 'Make this a target'}</button>
          )}
          <button onClick={onPlan} disabled={!!busy} className={primaryBtn}><CalendarCheck className="w-4 h-4" />{busy === 'plan' ? 'Building your plan…' : 'Build a 30-day plan'}</button>
        </div>
      </section>

      {gap.next_steps.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="font-semibold text-gray-800 mb-2">Next steps</h3>
          <ol className="space-y-2">
            {gap.next_steps.map((s, i) => {
              const Icon = STEP_ICON[s.kind]
              const link = s.kind === 'paper' || s.kind === 'retake' ? practice
                : s.kind === 'project' || s.kind === 'verify' ? '/portal/achievements'
                : s.kind === 'drive' && s.drive_id ? `/portal/drives/${s.drive_id}/kit` : null
              return (
                <li key={i} className={cn('flex items-start gap-3 rounded-lg px-3 py-2', s.kind === 'eligibility' ? 'bg-amber-50' : 'bg-gray-50')}>
                  <span className="text-xs font-semibold text-gray-400 w-4 shrink-0 mt-0.5">{i + 1}</span>
                  <Icon className={cn('w-4 h-4 shrink-0 mt-0.5', s.kind === 'eligibility' ? 'text-amber-600' : 'text-primary-600')} aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-gray-900">{s.title}</p>
                    <p className="text-xs text-gray-600">{s.detail}</p>
                  </div>
                  {link && <Link to={link} className="text-xs font-medium text-primary-600 hover:underline shrink-0 mt-0.5">Go</Link>}
                </li>
              )
            })}
          </ol>
        </section>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="font-semibold text-gray-800 mb-2">What you can already show</h3>
          {gap.have.length === 0 ? <p className="text-sm text-gray-400">Nothing on your profile matches yet.</p> : (
            <ul className="space-y-1.5">
              {gap.have.map((h) => (
                <li key={h.requirement} className="flex items-start gap-2 text-sm">
                  {h.verified ? <BadgeCheck className="w-4 h-4 text-green-600 shrink-0 mt-0.5" aria-hidden="true" />
                    : <UserRound className="w-4 h-4 text-gray-400 shrink-0 mt-0.5" aria-hidden="true" />}
                  <span><span className="font-medium text-gray-800">{h.requirement}</span>
                    <span className="text-xs text-gray-500"> · {h.skill}, {h.backing}</span></span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="font-semibold text-gray-800 mb-2">Gaps</h3>
          {gap.gaps.length === 0 ? <p className="text-sm text-green-700">None — you can show everything this role lists.</p> : (
            <ul className="flex flex-wrap gap-1.5">
              {gap.gaps.map((g) => <li key={g} className="px-2 py-0.5 rounded-full bg-orange-50 border border-orange-200 text-xs text-orange-800">{g}</li>)}
            </ul>
          )}
        </section>
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="font-semibold text-gray-800 mb-2">Eligibility</h3>
          {gap.eligibility.length === 0 ? <p className="text-sm text-gray-400">No published criteria on file.</p> : (
            <ul className="space-y-1.5">
              {gap.eligibility.map((e) => (
                <li key={e.label} className="flex items-start gap-2 text-sm">
                  {e.ok ? <Check className="w-4 h-4 text-green-600 shrink-0 mt-0.5" aria-hidden="true" />
                    : <X className="w-4 h-4 text-red-600 shrink-0 mt-0.5" aria-hidden="true" />}
                  <span><span className="font-medium text-gray-800">{e.label}</span>
                    <span className="sr-only">{e.ok ? ' — met' : ' — not met'}</span>
                    <span className="text-xs text-gray-500"> · {e.detail}</span></span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="font-semibold text-gray-800 mb-2">{gap.company.name} mock papers</h3>
          <ul className="space-y-1.5 text-sm">
            {(['role', 'general'] as const).map((k) => (
              <li key={k} className="flex items-center justify-between gap-2">
                <span className="text-gray-700">{k === 'role' ? `${gap.role.title} paper` : 'General screening test'}</span>
                {gap.papers[k] ? <span className="font-semibold text-gray-900">{Math.round(gap.papers[k]!.score)}%
                  <span className="text-xs font-normal text-gray-400"> · {formatDate(gap.papers[k]!.at)}</span></span>
                  : <span className="text-xs text-gray-400">Not sat yet</span>}
              </li>
            ))}
          </ul>
          {gap.drives.length > 0 && (
            <p className="text-xs text-gray-600 mt-3 flex items-center gap-1.5">
              <Briefcase className="w-3.5 h-3.5" aria-hidden="true" />
              Upcoming drive: {gap.drives[0].job_role}{gap.drives[0].drive_date && `, ${formatDate(gap.drives[0].drive_date)}`}
            </p>
          )}
          <Link to={practice} className={cn(ghostBtn, 'mt-3')}><ClipboardList className="w-3.5 h-3.5" />Sit a {gap.company.name} paper</Link>
        </section>
      </div>
      {gap.company.id && <HiringPatterns companyId={gap.company.id} companyBar={false} />}
      <StudentTechRadar companyId={gap.company.id} companyName={gap.company.id ? null : gap.company.name} />
    </div>
  )
}
