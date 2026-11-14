import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Building2, Eye, FileText, Search, Star } from 'lucide-react'
import api from '@/lib/api'
import type { SkillLevel, TalentCard } from '@/types'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'
import { LEVELS } from '@/pages/portal/PassportView'
import { inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { useTalent } from './TalentLayout'

/** A skill chip, coloured by how far the skill is backed. */
export function SkillChip({ label, level, hit }: { label: string; level: SkillLevel; hit?: boolean }) {
  const l = LEVELS[level]
  return (
    <span title={l.hint}
      className={cn('inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-xs', l.className,
        hit && 'ring-2 ring-primary-300')}>
      {level === 'verified' && <l.icon className="w-3 h-3" aria-label="Verified" />}{label}
    </span>
  )
}

export function ViewsMeter() {
  const { account } = useTalent()
  const { used, limit } = account.plan.views
  return (
    <p className="text-xs text-gray-500">
      <span className="font-medium text-gray-800 tabular-nums">{used} of {limit}</span> new profiles opened this month
      on {account.plan.label} · <Link to="/talent/plan" className="text-primary-600 hover:underline">Plan</Link>
    </p>
  )
}

/** Search the students who chose to be found, by the skills they've shown. */
export default function TalentSearch() {
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [form, setForm] = useState({
    skills: params.get('skills') ?? '', programme: params.get('programme') ?? '',
    college: params.get('college') ?? '',
    from: params.get('from') ?? '', to: params.get('to') ?? '', verified: params.get('verified') === '1',
  })
  const [data, setData] = useState<{ total: number; results: TalentCard[] } | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const run = async (f = form) => {
    setLoading(true)
    setError('')
    try {
      const { data: res } = await api.get('/talent/search', {
        params: {
          skills: f.skills, programme: f.programme || undefined, college: f.college || undefined,
          verified_only: f.verified || undefined,
          graduation_from: f.from || undefined, graduation_to: f.to || undefined,
        },
      })
      setData(res)
      setParams(Object.fromEntries(Object.entries({
        skills: f.skills, programme: f.programme, college: f.college, from: f.from, to: f.to, verified: f.verified ? '1' : '',
      }).filter(([, v]) => v)), { replace: true })
    } catch (e) {
      setError(apiError(e, 'Could not search. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { run() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const toggleShortlist = async (c: TalentCard) => {
    try {
      if (c.shortlisted) await api.delete(`/talent/shortlist/${c.id}`)
      else await api.put(`/talent/shortlist/${c.id}`, {})
      setData((d) => d && { ...d, results: d.results.map((r) => r.id === c.id ? { ...r, shortlisted: !c.shortlisted } : r) })
    } catch (e) {
      toast.error(apiError(e, 'Could not update the shortlist.'))
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Find students</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-2xl">
            Everyone here chose to be found. Skills marked verified were confirmed by training they completed or work their college checked.
          </p>
        </div>
        <ViewsMeter />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); run() }}
        className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 md:grid-cols-[2fr_1fr_1fr_auto_auto] gap-3 items-end">
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Skills, separated by commas</span>
          <input value={form.skills} onChange={(e) => setForm({ ...form, skills: e.target.value })}
            maxLength={400} className={inputClass} placeholder="e.g. Python, SQL, React" />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Degree or field</span>
          <input value={form.programme} onChange={(e) => setForm({ ...form, programme: e.target.value })}
            maxLength={80} className={inputClass} placeholder="B.Tech, MBA, Computer Science…" />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">College</span>
          <input value={form.college} onChange={(e) => setForm({ ...form, college: e.target.value })}
            maxLength={120} className={inputClass} placeholder="Name, or Independent" />
        </label>
        <fieldset className="block">
          <legend className="block text-xs font-medium text-gray-500 mb-1">Graduating</legend>
          <div className="flex items-center gap-1.5">
            <input aria-label="Graduating from year" type="number" inputMode="numeric" value={form.from}
              onChange={(e) => setForm({ ...form, from: e.target.value })} className={cn(inputClass, 'w-20')} placeholder="from" />
            <span className="text-gray-400">–</span>
            <input aria-label="Graduating to year" type="number" inputMode="numeric" value={form.to}
              onChange={(e) => setForm({ ...form, to: e.target.value })} className={cn(inputClass, 'w-20')} placeholder="to" />
          </div>
        </fieldset>
        <button type="submit" disabled={loading} className={primaryBtn}>
          <Search className="w-4 h-4" />{loading ? 'Searching…' : 'Search'}
        </button>
        <label className="md:col-span-5 inline-flex items-center gap-2 text-sm text-gray-700">
          <input type="checkbox" checked={form.verified} onChange={(e) => setForm({ ...form, verified: e.target.checked })}
            className="rounded border-gray-300 text-primary-600 focus:ring-primary-500" />
          Only count verified skills
        </label>
      </form>

      {error && <ErrorNote text={error} />}
      {data && (
        <section className="space-y-3" aria-live="polite">
          <p className="text-sm text-gray-500">
            {data.total === 0 ? 'No one matches yet. Try fewer skills, or leave the degree empty.'
              : `${data.total} ${data.total === 1 ? 'student matches' : 'students match'}${data.total > data.results.length ? `; the best ${data.results.length} are shown` : ''}.`}
          </p>
          <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {data.results.map((c) => <Card key={c.id} c={c} onShortlist={() => toggleShortlist(c)} />)}
          </ul>
        </section>
      )}
    </div>
  )
}

function Card({ c, onShortlist }: { c: TalentCard; onShortlist: () => void }) {
  const matched = new Set(c.matched.map((m) => m.toLowerCase()))
  return (
    <li className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold text-gray-900 truncate">
            {c.name ?? `${[c.programme, c.branch].filter(Boolean).join(', ')}`}
          </p>
          <p className="mt-0.5 flex items-center gap-1 text-sm font-medium text-gray-700 min-w-0">
            <Building2 className="w-3.5 h-3.5 shrink-0 text-gray-400" aria-hidden="true" />
            <span className="truncate">{c.college ?? 'Independent (no college)'}</span>
          </p>
          <p className="text-xs text-gray-500">
            {c.name && `${[c.programme, c.branch].filter(Boolean).join(', ')} · `}
            Graduating {c.graduation_year}
          </p>
        </div>
        {c.match !== null && (
          <div className="text-right shrink-0">
            <p className="text-lg font-semibold tabular-nums text-gray-900">{c.match}%</p>
            <p className="text-[11px] text-gray-500">skill match</p>
          </div>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {c.skills.map((s) => <SkillChip key={s.label} label={s.label} level={s.level} hit={matched.has(s.label.toLowerCase())} />)}
        {c.skill_count > c.skills.length && <span className="text-xs text-gray-400 self-center">+{c.skill_count - c.skills.length} more</span>}
      </div>
      {c.missing.length > 0 && <p className="text-xs text-gray-500">Not shown: {c.missing.join(', ')}</p>}
      <div className="flex items-center justify-between gap-2 mt-auto pt-1">
        <span className="text-xs text-gray-500 inline-flex items-center gap-3">
          <span>{c.verified_skills} verified</span>
          {c.has_resume && <span className="inline-flex items-center gap-1"><FileText className="w-3.5 h-3.5" aria-hidden="true" />Resume</span>}
        </span>
        <div className="flex items-center gap-2">
          <button type="button" onClick={onShortlist} aria-pressed={c.shortlisted}
            aria-label={c.shortlisted ? 'Remove from shortlist' : 'Add to shortlist'}
            className={cn('p-1.5 rounded-lg border', c.shortlisted ? 'border-amber-300 bg-amber-50 text-amber-600' : 'border-gray-200 text-gray-400 hover:text-gray-600')}>
            <Star className={cn('w-4 h-4', c.shortlisted && 'fill-current')} />
          </button>
          <Link to={`/talent/students/${c.id}`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-primary-600 text-white hover:bg-primary-700">
            <Eye className="w-4 h-4" aria-hidden="true" />{c.unlocked ? 'View profile' : 'Open profile'}
          </Link>
        </div>
      </div>
    </li>
  )
}
