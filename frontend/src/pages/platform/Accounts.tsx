import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import api from '@/lib/api'
import type { AccountsSummary } from '@/types'
import { useToast } from '@/components/ui/toast'
import { CHART_AXIS, Empty, Panel, SERIES, Stat } from '@/pages/analytics/parts'

/**
 * Who has an account on MyJobCoach - every college plus the students and
 * employers who signed up on their own - and a CSV of all of them.
 */

const ROLE_LABELS: Record<string, string> = {
  super_admin: 'Platform admin',
  principal: 'Principal',
  pro_chancellor: 'Pro-chancellor',
  deputy_pro_chancellor: 'Deputy pro-chancellor',
  placement_officer: 'Placement officer',
  department_coordinator: 'Department coordinator',
  student: 'Student',
  mentor: 'Mentor',
  recruiter: 'College recruiter',
  employer: 'Employer (open portal)',
}

const n = (v: number) => v.toLocaleString('en-IN')
const monthLabel = (ym: string) =>
  new Date(`${ym}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' })

export default function Accounts() {
  const toast = useToast()
  const [data, setData] = useState<AccountsSummary | null>(null)
  const [error, setError] = useState('')
  const [role, setRole] = useState('')
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    api.get<AccountsSummary>('/accounts/summary')
      .then((r) => setData(r.data))
      .catch(() => setError('Could not load the account counts.'))
  }, [])

  const exportCsv = async () => {
    setExporting(true)
    try {
      const r = await api.get('/accounts/export.csv', {
        responseType: 'blob',
        params: role ? { role } : undefined,
      })
      const url = URL.createObjectURL(r.data as Blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `myjobcoach-accounts${role ? `-${role}` : ''}-${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      toast.error('Could not export the accounts.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500 max-w-2xl">
          Everyone with a MyJobCoach account: college staff and students, mentors, recruiters, and the
          students and employers who signed up on their own.
        </p>
        <div className="flex items-center gap-2">
          <label htmlFor="export-role" className="sr-only">Accounts to export</label>
          <select
            id="export-role"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700"
          >
            <option value="">All accounts</option>
            {Object.entries(ROLE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}s</option>
            ))}
          </select>
          <button
            type="button"
            onClick={exportCsv}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-primary-700 disabled:opacity-60"
          >
            <Download className="w-4 h-4" aria-hidden="true" />
            {exporting ? 'Exporting…' : 'Export CSV'}
          </button>
        </div>
      </div>

      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {!data && !error && <p className="text-sm text-gray-400">Loading…</p>}

      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Stat label="Total accounts" value={n(data.total)} hint={`${n(data.active)} active`} />
            <Stat label="New this month" value={n(data.new_this_month)} hint={`${n(data.new_last_7_days)} in the last 7 days`} />
            <Stat label="Self sign-ups" value={n(data.self_signups)}
              hint="Students and employers who registered on their own, with no college" />
            <Stat label="Sign-ups awaiting email confirmation" value={n(data.self_signups_pending)} />
          </div>

          <Panel title="New accounts by month" note="The last twelve months, on Indian time.">
            {data.by_month.every((m) => m.count === 0) ? <Empty>No accounts in the last year.</Empty> : (
              <div className="h-48" role="img"
                aria-label={`New accounts per month over the last year, ${n(data.by_month.reduce((s, m) => s + m.count, 0))} in total`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_month.map((m) => ({ month: monthLabel(m.month), count: m.count }))}
                    margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
                    <XAxis dataKey="month" tick={CHART_AXIS} tickLine={false} axisLine={{ stroke: '#e5e7eb' }} />
                    <YAxis tick={CHART_AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip cursor={{ fill: '#f3f4f6' }} formatter={(v: number) => [n(v), 'New accounts']} />
                    <Bar dataKey="count" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={28} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel title="By role">
              <Breakdown rows={data.by_role.map((r) => ({ name: ROLE_LABELS[r.role] ?? r.role, count: r.count }))}
                total={data.total} />
            </Panel>
            <Panel title="By college" note={`${n(data.colleges)} colleges. Platform admins are left out.`}>
              <Breakdown rows={data.by_college} total={data.by_college.reduce((s, r) => s + r.count, 0)} />
            </Panel>
          </div>
        </>
      )}
    </div>
  )
}

function Breakdown({ rows, total }: { rows: { name: string; count: number }[]; total: number }) {
  if (!rows.length) return <Empty>No accounts yet.</Empty>
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-gray-500">
          <th className="font-medium pb-1">Name</th>
          <th className="font-medium pb-1 text-right">Accounts</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.name} className="border-t border-gray-100">
            <td className="py-1.5 pr-2">
              <span className="text-gray-800">{r.name}</span>
              <div className="h-1 mt-1 rounded-full bg-gray-100 overflow-hidden" aria-hidden="true">
                <div className="h-full rounded-full" style={{ width: `${total ? (r.count / total) * 100 : 0}%`, background: SERIES }} />
              </div>
            </td>
            <td className="py-1.5 text-right tabular-nums font-medium text-gray-900">{n(r.count)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
