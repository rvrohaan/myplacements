import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Compass, Plus, X, Sparkles, Building2, IndianRupee, Check, CalendarRange } from 'lucide-react'
import api from '@/lib/api'
import type { CareerProfile, CareerRecommendation, CareerTarget, RoleReadiness } from '@/types'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote, ReadinessCard, Thinking } from './coach-ui'

const MAX_TARGETS = 3

export default function Career() {
  const toast = useToast()
  const [profile, setProfile] = useState<CareerProfile | null>(null)
  const [targets, setTargets] = useState<CareerTarget[]>([])
  const [goal, setGoal] = useState('')
  const [interests, setInterests] = useState('')
  const [ctc, setCtc] = useState('')
  const [location, setLocation] = useState('')
  const [higherStudies, setHigherStudies] = useState(false)
  const [newRole, setNewRole] = useState('')
  const [readiness, setReadiness] = useState<RoleReadiness[]>([])
  const [saving, setSaving] = useState(false)
  const [recommending, setRecommending] = useState(false)
  const [error, setError] = useState('')

  const load = (p: CareerProfile) => {
    setProfile(p)
    setTargets(p.targets)
    setGoal(p.career_goal || '')
    setInterests(p.interests || '')
    setCtc(p.expected_ctc != null ? String(p.expected_ctc) : '')
    setLocation(p.location_preference || '')
    setHigherStudies(p.higher_studies_plan)
  }

  const loadReadiness = () =>
    api.get('/portal/me/readiness').then((r) => setReadiness(r.data.roles)).catch(() => {})

  useEffect(() => {
    api.get<CareerProfile>('/portal/me/career').then((r) => load(r.data)).catch(() => setError('Could not load your career goals.'))
    loadReadiness()
  }, [])

  const save = async (nextTargets = targets) => {
    setSaving(true)
    try {
      const ctcNum = ctc.trim() ? Number(ctc) : null
      const { data } = await api.put<CareerProfile>('/portal/me/career', {
        targets: nextTargets,
        career_goal: goal,
        interests,
        expected_ctc: ctcNum != null && !Number.isNaN(ctcNum) ? ctcNum : null,
        location_preference: location,
        higher_studies_plan: higherStudies,
      })
      load(data)
      await loadReadiness()
      toast.success('Career goals saved')
    } catch (err) {
      toast.error(apiError(err, 'Could not save your goals.'))
    } finally {
      setSaving(false)
    }
  }

  const addTarget = (role: string, skills: string[] = []) => {
    const r = role.trim()
    if (!r) return
    if (targets.some((t) => !t.company_id && t.role.toLowerCase() === r.toLowerCase())) {
      toast.info(`${r} is already one of your targets`)
      return
    }
    if (targets.length >= MAX_TARGETS) {
      toast.info(`You can focus on up to ${MAX_TARGETS} roles. Remove one first.`)
      return
    }
    const next = [...targets, { role: r, skills }]
    setTargets(next)
    setNewRole('')
    save(next)
  }

  // By position: the same role can be a target at two employers.
  const removeTarget = (index: number) => {
    const next = targets.filter((_, j) => j !== index)
    setTargets(next)
    save(next)
  }

  const recommend = async () => {
    setRecommending(true)
    setError('')
    try {
      const { data } = await api.post<CareerProfile>('/portal/me/career/recommend')
      setProfile(data)
    } catch (err) {
      setError(apiError(err, 'Could not get recommendations. Please try again.'))
    } finally {
      setRecommending(false)
    }
  }

  if (!profile) {
    return error ? <ErrorNote text={error} /> : <div className="text-center py-20 text-gray-400">Loading...</div>
  }

  const input = 'w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500'

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Compass className="w-6 h-6 text-primary-600" /> My Career
        </h1>
        <p className="text-sm text-gray-500">
          Choose the roles you're aiming for. Your readiness is measured separately for each one.
        </p>
      </div>

      {/* Target roles */}
      <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800">Target roles <span className="text-gray-400 font-normal">(up to {MAX_TARGETS}, first is your main goal)</span></h2>
        <div className="flex flex-wrap gap-2">
          {targets.length === 0 && <p className="text-sm text-gray-400">No target roles yet. Add one below or get AI suggestions.</p>}
          {targets.map((t, i) => (
            <span key={`${t.role}-${t.company_id ?? ''}`} className="flex items-center gap-1.5 pl-3 pr-1.5 py-1 rounded-full bg-primary-50 text-primary-800 text-sm">
              {i === 0 && <span className="text-[10px] font-semibold uppercase text-primary-500">Main</span>}
              {t.role}{t.company && <span className="text-primary-600"> at {t.company}</span>}
              <button onClick={() => removeTarget(i)} disabled={saving} aria-label={`Remove ${t.role}${t.company ? ` at ${t.company}` : ''}`} className="p-0.5 rounded-full hover:bg-primary-100">
                <X className="w-3.5 h-3.5" />
              </button>
            </span>
          ))}
        </div>
        {targets.length < MAX_TARGETS && (
          <form
            onSubmit={(e) => { e.preventDefault(); addTarget(newRole) }}
            className="flex gap-2"
          >
            <input
              list="catalogue-roles"
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              placeholder="e.g. Software Developer, Data Analyst"
              className={input}
              maxLength={80}
            />
            <datalist id="catalogue-roles">
              {profile.catalogue_roles.map((r) => <option key={r} value={r} />)}
            </datalist>
            <button
              type="submit"
              disabled={saving || !newRole.trim()}
              className="flex items-center gap-1 px-3 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-50"
            >
              <Plus className="w-4 h-4" /> Add
            </button>
          </form>
        )}
      </section>

      {/* Readiness */}
      {readiness.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-gray-700">Where you stand</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {readiness.map((r, i) => <ReadinessCard key={r.role} data={r} compact={i > 0} />)}
          </div>
          <p className="text-xs text-gray-400">
            Scores come only from what's on record: your skills, resume, practice tests, evaluated mock answers,
            real interview rounds and training attendance. Want a plan to raise it?{' '}
            <Link to="/portal/plan" className="text-primary-600 hover:underline">Build my 30-day plan →</Link>
          </p>
        </section>
      )}

      {/* About me */}
      <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800">About my goals</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="sm:col-span-2 block">
            <span className="block text-xs font-medium text-gray-500 mb-1">My career goal, in my own words</span>
            <textarea value={goal} onChange={(e) => setGoal(e.target.value)} rows={2} maxLength={1000} className={input}
              placeholder="e.g. Join a product company as a backend developer and move into system design" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Interests</span>
            <input value={interests} onChange={(e) => setInterests(e.target.value)} maxLength={500} className={input} placeholder="e.g. web apps, data, finance" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Preferred location</span>
            <input value={location} onChange={(e) => setLocation(e.target.value)} maxLength={200} className={input} placeholder="e.g. Bengaluru, Remote" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Expected salary (LPA)</span>
            <input type="number" min={0} max={200} step="0.5" value={ctc} onChange={(e) => setCtc(e.target.value)} className={input} />
          </label>
          <label className="flex items-center gap-2 text-sm text-gray-700 sm:mt-5">
            <input type="checkbox" checked={higherStudies} onChange={(e) => setHigherStudies(e.target.checked)} className="rounded" />
            I'm also considering higher studies
          </label>
        </div>
        <button
          onClick={() => save()}
          disabled={saving}
          className="px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-60"
        >
          {saving ? 'Saving...' : 'Save'}
        </button>
      </section>

      {/* Recommender */}
      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div>
            <h2 className="text-sm font-semibold text-gray-800">Roles that suit you</h2>
            <p className="text-xs text-gray-500">AI suggestions from your branch, skills, projects and goals. Save your goals first for better matches.</p>
          </div>
          <button
            onClick={recommend}
            disabled={recommending}
            className="flex items-center gap-2 px-4 py-2 rounded-lg border border-primary-200 bg-primary-50 hover:bg-primary-100 text-primary-700 text-sm font-medium disabled:opacity-60"
          >
            <Sparkles className="w-4 h-4" />
            {recommending ? 'Thinking...' : profile.recommendations.length ? 'Refresh suggestions' : 'Suggest roles for me'}
          </button>
        </div>
        {error && <ErrorNote text={error} />}
        {recommending ? (
          <Thinking text="Matching your profile to career paths..." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {profile.recommendations.map((rec) => (
              <RecommendationCard
                key={rec.role}
                rec={rec}
                added={targets.some((t) => t.role.toLowerCase() === rec.role.toLowerCase())}
                onAdd={() => addTarget(rec.role, rec.required_skills)}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

function RecommendationCard({ rec, added, onAdd }: { rec: CareerRecommendation; added: boolean; onAdd: () => void }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col gap-3">
      <div>
        <p className="font-semibold text-gray-900">{rec.role}</p>
        {rec.fit && <p className="text-sm text-primary-700 mt-0.5">{rec.fit}</p>}
        {rec.description && <p className="text-xs text-gray-500 mt-1">{rec.description}</p>}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {rec.required_skills.map((s) => {
          const gap = rec.skill_gaps.some((g) => g.toLowerCase() === s.toLowerCase())
          return (
            <span key={s} className={gap ? 'px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 text-[11px]' : 'px-2 py-0.5 rounded-full bg-green-50 text-green-700 text-[11px]'}>
              {s}
            </span>
          )
        })}
      </div>
      <div className="text-xs text-gray-500 space-y-1">
        {rec.salary_range_lpa && (
          <p className="flex items-center gap-1.5"><IndianRupee className="w-3.5 h-3.5" />{rec.salary_range_lpa[0]}–{rec.salary_range_lpa[1]} LPA typical for freshers</p>
        )}
        {rec.employers.length > 0 && (
          <p className="flex items-start gap-1.5"><Building2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />{rec.employers.join(', ')}</p>
        )}
      </div>
      {(rec.plan.d30 || rec.plan.d60 || rec.plan.d90) && (
        <div className="text-xs space-y-1 border-t border-gray-100 pt-2">
          <p className="flex items-center gap-1.5 font-medium text-gray-600"><CalendarRange className="w-3.5 h-3.5" />30 / 60 / 90 days</p>
          {(['d30', 'd60', 'd90'] as const).map((k) => rec.plan[k] && (
            <p key={k} className="text-gray-500"><span className="font-medium text-gray-700">Day {k.slice(1)}:</span> {rec.plan[k]}</p>
          ))}
        </div>
      )}
      <button
        onClick={onAdd}
        disabled={added}
        className="mt-auto flex items-center justify-center gap-1.5 py-2 rounded-lg text-sm font-medium border border-primary-200 text-primary-700 hover:bg-primary-50 disabled:border-green-200 disabled:bg-green-50 disabled:text-green-700"
      >
        {added ? <><Check className="w-4 h-4" /> In my targets</> : <><Plus className="w-4 h-4" /> Make this a target</>}
      </button>
    </div>
  )
}
