import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BriefcaseBusiness, LogOut, Search, Download, Check, X, BadgeCheck, FileText, CalendarDays, Users, ListChecks } from 'lucide-react'
import api from '@/lib/api'
import type { Candidate, CandidateProfile, RecruiterDrive } from '@/types'
import { cn, formatCTC, formatDate } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { useToast } from '@/components/ui/toast'
import { Modal, ModalClose, ModalTitle } from '@/components/ui/modal'
import PassportView from '@/pages/portal/PassportView'

function err(e: unknown, fallback: string) {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : fallback
}

interface Me { name?: string; designation?: string | null; company: { id: number; name?: string }; college?: string }

/**
 * A company recruiter's view of one college: their company's drives, every
 * student each open drive's own criteria make eligible, and the shortlist.
 */
export default function RecruiterWorkspace() {
  const navigate = useNavigate()
  const logout = useAuthStore((s) => s.logout)
  const [me, setMe] = useState<Me | null>(null)
  const [drives, setDrives] = useState<RecruiterDrive[] | null>(null)
  const [driveId, setDriveId] = useState<number | null>(null)
  const [error, setError] = useState('')

  const loadDrives = () => api.get<RecruiterDrive[]>('/recruiter/drives').then((r) => {
    setDrives(r.data)
    setDriveId((cur) => cur ?? r.data.find((d) => d.open)?.id ?? null)
  })

  useEffect(() => {
    api.get<Me>('/recruiter/me').then((r) => setMe(r.data)).catch((e) => setError(err(e, 'Could not load your account.')))
    loadDrives().catch(() => {})
  }, [])

  const drive = drives?.find((d) => d.id === driveId) ?? null

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-200 sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 flex items-center justify-between h-14">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-8 h-8 bg-gradient-to-br from-indigo-500 to-blue-600 rounded-lg flex items-center justify-center shrink-0">
              <BriefcaseBusiness className="w-5 h-5 text-white" />
            </div>
            <div className="leading-tight min-w-0">
              <p className="text-sm font-semibold text-gray-900 truncate">{me?.company.name ?? 'Recruiter access'}</p>
              <p className="text-[11px] text-gray-500 truncate">{me?.college ? `Campus hiring at ${me.college}` : 'MyPlacement.AI'}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-sm text-gray-600 hidden sm:inline">{me?.name}</span>
            <button onClick={() => { logout(); navigate('/login') }} className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-red-600">
              <LogOut className="w-4 h-4" /><span className="hidden sm:inline">Log out</span>
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-5">
        {error ? (
          <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-sm text-gray-600">{error}</div>
        ) : !drives ? <p className="text-center py-20 text-gray-400">Loading...</p> : drives.length === 0 ? (
          <div className="bg-white rounded-xl border border-gray-200 p-10 text-center text-sm text-gray-500">
            No drives for {me?.company.name} yet. The placement cell will add one; it appears here as soon as they do.
          </div>
        ) : (
          <>
            <div className="flex gap-3 overflow-x-auto pb-1">
              {drives.map((d) => (
                <button key={d.id} onClick={() => setDriveId(d.id)} aria-pressed={d.id === driveId}
                  className={cn('text-left rounded-xl border p-3 min-w-[220px] transition-colors',
                    d.id === driveId ? 'border-indigo-400 bg-indigo-50' : 'border-gray-200 bg-white hover:border-gray-300')}>
                  <p className="font-semibold text-gray-900 text-sm">{d.job_role}</p>
                  <p className="text-xs text-gray-500 flex items-center gap-1"><CalendarDays className="w-3.5 h-3.5" />{d.drive_date ? formatDate(d.drive_date) : 'Date TBC'} · <span className="capitalize">{d.status}</span></p>
                  <p className="text-xs text-gray-600 mt-1">
                    {d.open ? `${d.eligible} eligible · ${d.shortlisted} shortlisted` : `${d.applied} took part`}
                  </p>
                </button>
              ))}
            </div>
            {drive && (drive.open
              ? <DriveCandidates key={drive.id} drive={drive} onChanged={() => loadDrives().catch(() => {})} />
              : <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-sm text-gray-500">This drive is {drive.status}; the shortlist is closed.</div>)}
          </>
        )}
      </main>
    </div>
  )
}

type Show = 'all' | 'shortlisted' | 'not_shortlisted' | 'applied'

function DriveCandidates({ drive, onChanged }: { drive: RecruiterDrive; onChanged: () => void }) {
  const toast = useToast()
  const [rows, setRows] = useState<Candidate[] | null>(null)
  const [reqs, setReqs] = useState<{ list: string[]; source: string }>({ list: [], source: '' })
  const [q, setQ] = useState('')
  const [branch, setBranch] = useState('')
  const [minCgpa, setMinCgpa] = useState('')
  const [show, setShow] = useState<Show>('all')
  const [sort, setSort] = useState<'match' | 'cgpa' | 'name'>('match')
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [busy, setBusy] = useState(false)
  const [viewing, setViewing] = useState<number | null>(null)

  const load = () => api.get(`/recruiter/drives/${drive.id}/candidates`).then((r) => {
    setRows(r.data.candidates)
    setReqs({ list: r.data.requirements, source: r.data.requirements_source })
  }).catch(() => setRows([]))
  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const branches = useMemo(() => Array.from(new Set((rows ?? []).map((r) => r.branch))).sort(), [rows])
  const shown = useMemo(() => {
    const term = q.trim().toLowerCase()
    const floor = minCgpa ? Number(minCgpa) : null
    const list = (rows ?? []).filter((r) =>
      (!term || [r.name, ...r.skills].join(' ').toLowerCase().includes(term)) &&
      (!branch || r.branch === branch) &&
      (floor == null || (r.cgpa ?? 0) >= floor) &&
      (show === 'all' || (show === 'shortlisted' ? r.shortlisted : show === 'applied' ? r.applied : !r.shortlisted)))
    const by = {
      match: (a: Candidate, b: Candidate) => (b.skill_match ?? 0) - (a.skill_match ?? 0) || (b.cgpa ?? 0) - (a.cgpa ?? 0),
      cgpa: (a: Candidate, b: Candidate) => (b.cgpa ?? 0) - (a.cgpa ?? 0),
      name: (a: Candidate, b: Candidate) => (a.name ?? '').localeCompare(b.name ?? ''),
    }[sort]
    return [...list].sort(by)
  }, [rows, q, branch, minCgpa, show, sort])

  const act = async (action: 'shortlist' | 'unshortlist', ids: number[]) => {
    if (!ids.length) return
    setBusy(true)
    try {
      const { data } = await api.post(`/recruiter/drives/${drive.id}/${action}`, { student_ids: ids })
      if (action === 'shortlist') {
        toast.success(`${data.shortlisted} shortlisted${data.unchanged ? ` · ${data.unchanged} already further along` : ''}`)
      } else {
        toast.success(`${data.removed + data.reverted} removed from the shortlist`)
      }
      setSelected(new Set())
      await load()
      onChanged()
    } catch (e) {
      toast.error(err(e, 'Could not update the shortlist.'))
    } finally {
      setBusy(false)
    }
  }

  const download = async () => {
    try {
      const r = await api.get(`/recruiter/drives/${drive.id}/shortlist.csv`, { responseType: 'blob' })
      const url = URL.createObjectURL(r.data)
      const a = document.createElement('a')
      a.href = url
      a.download = `shortlist-${drive.job_role.replace(/\W+/g, '-')}.csv`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      toast.error('Could not download the shortlist.')
    }
  }

  if (!rows) return <p className="text-center py-10 text-gray-400">Finding eligible students...</p>
  const allShownSelected = shown.length > 0 && shown.every((r) => selected.has(r.student_id))
  const toggleAll = () => setSelected(allShownSelected ? new Set() : new Set(shown.map((r) => r.student_id)))
  const selectedIds = Array.from(selected)
  const shortlistedCount = rows.filter((r) => r.shortlisted).length

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-gray-900">{drive.job_role}</h1>
            <p className="text-xs text-gray-500">
              Eligible: CGPA {drive.min_cgpa ?? 'any'}+ · up to {drive.max_backlogs ?? 'any'} backlogs · {drive.eligible_branches || 'all branches'}
              {drive.ctc_offered != null && ` · ${formatCTC(drive.ctc_offered)}`}{drive.location && ` · ${drive.location}`}
            </p>
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="flex items-center gap-1 text-gray-600"><Users className="w-4 h-4" />{rows.length} eligible</span>
            <span className="flex items-center gap-1 text-indigo-700 font-medium"><ListChecks className="w-4 h-4" />{shortlistedCount} shortlisted</span>
            <button onClick={download} disabled={!shortlistedCount} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-gray-700 disabled:opacity-50">
              <Download className="w-4 h-4" />Shortlist CSV
            </button>
          </div>
        </div>
        {reqs.list.length > 0 && (
          <p className="text-xs text-gray-500">
            Skill match is measured against {reqs.source}: {reqs.list.join(', ')}. Skills backed by college training count for more than self-declared ones.
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="w-4 h-4 text-gray-400 absolute left-2.5 top-2.5" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or skill" aria-label="Search candidates"
            className="pl-8 pr-3 py-2 border border-gray-300 rounded-lg text-sm w-48 focus:outline-none focus:ring-2 focus:ring-indigo-500" />
        </div>
        <select value={branch} onChange={(e) => setBranch(e.target.value)} aria-label="Branch" className="px-3 py-2 border border-gray-300 rounded-lg text-sm">
          <option value="">All branches</option>{branches.map((b) => <option key={b}>{b}</option>)}
        </select>
        <input type="number" step="0.1" min={0} max={10} value={minCgpa} onChange={(e) => setMinCgpa(e.target.value)}
          placeholder="Min CGPA" aria-label="Minimum CGPA" className="px-3 py-2 border border-gray-300 rounded-lg text-sm w-28" />
        <select value={show} onChange={(e) => setShow(e.target.value as Show)} aria-label="Show" className="px-3 py-2 border border-gray-300 rounded-lg text-sm">
          <option value="all">Everyone eligible</option>
          <option value="not_shortlisted">Not yet shortlisted</option>
          <option value="shortlisted">Shortlisted</option>
          <option value="applied">Applied themselves</option>
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} aria-label="Sort" className="px-3 py-2 border border-gray-300 rounded-lg text-sm">
          <option value="match">Best skill match</option><option value="cgpa">Highest CGPA</option><option value="name">Name</option>
        </select>
        {selected.size > 0 && (
          <div className="flex items-center gap-2 ml-auto">
            <span className="text-sm text-gray-600">{selected.size} selected</span>
            <button onClick={() => act('unshortlist', selectedIds)} disabled={busy} className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700"><X className="w-4 h-4" />Remove</button>
            <button onClick={() => act('shortlist', selectedIds)} disabled={busy} className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium"><Check className="w-4 h-4" />Shortlist</button>
          </div>
        )}
      </div>

      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm min-w-[760px]">
          <thead className="bg-gray-50 text-xs text-gray-500">
            <tr>
              <th className="px-3 py-2 w-8"><input type="checkbox" checked={allShownSelected} onChange={toggleAll} aria-label="Select all shown" /></th>
              <th className="px-3 py-2 text-left font-medium">Student</th>
              <th className="px-3 py-2 text-right font-medium">CGPA</th>
              <th className="px-3 py-2 text-left font-medium">Skill match</th>
              <th className="px-3 py-2 text-left font-medium">Experience</th>
              <th className="px-3 py-2 text-left font-medium">Status</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {shown.length === 0 && <tr><td colSpan={7} className="px-3 py-8 text-center text-gray-400">No students match these filters.</td></tr>}
            {shown.map((r) => (
              <tr key={r.student_id} className={cn(selected.has(r.student_id) && 'bg-indigo-50/40')}>
                <td className="px-3 py-2.5">
                  <input type="checkbox" checked={selected.has(r.student_id)} aria-label={`Select ${r.name}`}
                    onChange={() => { const n = new Set(selected); n.has(r.student_id) ? n.delete(r.student_id) : n.add(r.student_id); setSelected(n) }} />
                </td>
                <td className="px-3 py-2.5">
                  <button onClick={() => setViewing(r.student_id)} className="font-medium text-gray-900 hover:text-indigo-700 text-left">{r.name}</button>
                  <p className="text-xs text-gray-500">{r.branch} · {r.batch_year}{r.backlogs > 0 && ` · ${r.backlogs} backlog${r.backlogs > 1 ? 's' : ''}`}</p>
                </td>
                <td className="px-3 py-2.5 text-right font-medium text-gray-900">{r.cgpa ?? '—'}</td>
                <td className="px-3 py-2.5">
                  <div className="flex items-center gap-2">
                    <div className="w-16 h-1.5 rounded-full bg-gray-100 overflow-hidden">
                      <div className="h-full rounded-full bg-indigo-500" style={{ width: `${r.skill_match ?? 0}%` }} />
                    </div>
                    <span className="text-xs text-gray-700 tabular-nums">{r.skill_match ?? '—'}</span>
                    {r.verified_skills > 0 && <span className="flex items-center gap-0.5 text-[11px] text-green-700" title="Skills backed by completed college training"><BadgeCheck className="w-3.5 h-3.5" />{r.verified_skills}</span>}
                  </div>
                  {r.missing.length > 0 && <p className="text-[11px] text-gray-400 truncate max-w-[220px]" title={r.missing.join(', ')}>Missing: {r.missing.join(', ')}</p>}
                </td>
                <td className="px-3 py-2.5 text-xs text-gray-600">
                  {r.projects} project{r.projects === 1 ? '' : 's'} · {r.internships} internship{r.internships === 1 ? '' : 's'}
                  {r.has_resume && <FileText className="inline w-3.5 h-3.5 ml-1 text-gray-400" aria-label="Has resume" />}
                </td>
                <td className="px-3 py-2.5">
                  {r.shortlisted
                    ? <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-indigo-50 text-indigo-700 capitalize">{r.status?.replace(/_/g, ' ')}</span>
                    : r.applied ? <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-gray-100 text-gray-600">Applied</span>
                    : <span className="text-[11px] text-gray-400">Not applied</span>}
                </td>
                <td className="px-3 py-2.5 text-right">
                  {r.shortlisted
                    ? r.status === 'shortlisted' && <button onClick={() => act('unshortlist', [r.student_id])} disabled={busy} className="text-xs text-gray-500 hover:text-red-600">Remove</button>
                    : <button onClick={() => act('shortlist', [r.student_id])} disabled={busy} className="text-xs font-medium text-indigo-700 hover:text-indigo-900">Shortlist</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[11px] text-gray-400">
        Shortlisting adds a student to this drive's process even if they hadn't applied; the placement cell and the student both see it.
        Interview rounds and selections are managed by the placement cell.
      </p>

      {viewing != null && (
        <ProfileModal driveId={drive.id} studentId={viewing} onClose={() => setViewing(null)}
          onShortlist={async (shortlist) => { await act(shortlist ? 'shortlist' : 'unshortlist', [viewing]) }} />
      )}
    </div>
  )
}

function ProfileModal({ driveId, studentId, onClose, onShortlist }: { driveId: number; studentId: number; onClose: () => void; onShortlist: (s: boolean) => Promise<void> }) {
  const [p, setP] = useState<CandidateProfile | null>(null)
  const [error, setError] = useState('')
  const load = () => api.get<CandidateProfile>(`/recruiter/drives/${driveId}/candidates/${studentId}`).then((r) => setP(r.data)).catch((e) => setError(err(e, 'Could not load this profile.')))
  useEffect(() => { load() }, [studentId]) // eslint-disable-line react-hooks/exhaustive-deps
  const isShortlisted = p?.status && p.status !== 'registered' && p.status !== 'rejected' && p.status !== 'withdrawn'

  return (
    <Modal onClose={onClose} panelClassName="w-full max-w-3xl max-h-[92vh] overflow-y-auto" align="start">
      <div className="flex items-center justify-between px-6 py-3 border-b border-gray-200 sticky top-0 bg-white z-10">
        <ModalTitle>{p?.name ?? 'Candidate'}</ModalTitle>
        <div className="flex items-center gap-2">
          {p && (isShortlisted
            ? p.status === 'shortlisted' && <button onClick={async () => { await onShortlist(false); load() }} className="px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700">Remove from shortlist</button>
            : <button onClick={async () => { await onShortlist(true); load() }} className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium"><Check className="w-4 h-4" />Shortlist</button>)}
          <ModalClose />
        </div>
      </div>
      <div className="p-6 space-y-4">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {p && (
          <>
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold text-gray-900">Skill match for this role</p>
                <p className="text-lg font-bold text-indigo-700">{p.skill_fit.score ?? '—'}/100</p>
              </div>
              <p className="text-xs text-gray-600">{p.skill_fit.evidence}</p>
              <div className="flex flex-wrap gap-1.5">
                {p.skill_fit.matched.map((m) => (
                  <span key={m.requirement} className={cn('px-2 py-0.5 rounded-full text-[11px]', m.source === 'training' ? 'bg-green-100 text-green-800' : 'bg-white text-gray-700 border border-gray-200')}
                    title={m.source === 'training' ? 'Backed by completed training' : m.source === 'officer' ? 'On the college record' : 'Self-declared'}>
                    {m.source === 'training' && '✓ '}{m.requirement}
                  </span>
                ))}
                {p.skill_fit.missing.map((m) => <span key={m} className="px-2 py-0.5 rounded-full text-[11px] bg-orange-50 text-orange-700">{m}</span>)}
              </div>
              <p className="text-[11px] text-gray-500">{p.applied ? 'Applied to this drive themselves.' : 'Has not applied to this drive.'}</p>
            </div>
            <PassportView data={p} heading="College placement profile" />
          </>
        )}
      </div>
    </Modal>
  )
}
