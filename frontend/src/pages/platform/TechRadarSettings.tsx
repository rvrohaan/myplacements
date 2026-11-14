import { useCallback, useEffect, useState } from 'react'
import { PauseCircle, PlayCircle, Radar, RefreshCw } from 'lucide-react'
import api from '@/lib/api'
import type { PlatformTechRadar, TechDevelopment } from '@/types'
import { cn, formatDate, formatDateTime } from '@/lib/utils'
import { useConfirm } from '@/components/ui/confirm-context'
import { useToast } from '@/components/ui/toast'
import { TechRadarItems } from '@/components/TechRadarList'
import { apiError } from '@/pages/portal/coach-ui'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

/** The weekly TechRadar scan: its switch, a manual run, what's queued and what
 *  it found. Lives on the console because it spends the platform's credit. */
export default function TechRadarSettings() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<PlatformTechRadar | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.get<PlatformTechRadar>('/tech-radar/platform').then((r) => setData(r.data)).catch(() => setData(null))
  }, [])
  useEffect(load, [load])
  // While a scan runs in the background, look again every 20 seconds.
  useEffect(() => {
    if (!data?.running) return
    const t = window.setInterval(load, 20000)
    return () => window.clearInterval(t)
  }, [data?.running, load])

  if (!data) return null
  const on = data.schedule_enabled

  const toggle = async () => {
    if (!on && !(await confirm({
      title: 'Start the weekly TechRadar scan?',
      message: `Every ${DAYS[data.schedule.weekday]} it reads up to ${data.budget.companies_per_scan} companies’ official blogs and newsrooms with web search. Each run costs AI credit; the AI Usage page shows how much.`,
      confirmLabel: 'Start weekly scan',
    }))) return
    setBusy(true)
    try {
      const { data: res } = await api.put<PlatformTechRadar>('/tech-radar/platform', { schedule_enabled: !on })
      setData(res)
      toast.success(res.schedule_enabled ? 'Weekly TechRadar scan started' : 'Weekly TechRadar scan stopped')
    } catch (e) {
      toast.error(apiError(e, 'Could not change the schedule.'))
    } finally {
      setBusy(false)
    }
  }

  const scanNow = async () => {
    if (!(await confirm({
      title: 'Read the next companies now?',
      message: `${data.due_next.length} companies are due: ${data.due_next.slice(0, 6).join(', ')}${data.due_next.length > 6 ? '…' : ''}. It runs in the background and takes several minutes.`,
      confirmLabel: 'Scan now',
    }))) return
    try {
      await api.post('/tech-radar/scan')
      toast.success('Scan started. Findings appear here as it finishes.')
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not start a scan.'))
    }
  }

  const hide = async (d: TechDevelopment) => {
    try {
      await api.patch(`/tech-radar/developments/${d.id}`, { hidden: !d.hidden })
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not change it.'))
    }
  }

  const last = data.scans[0]
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-2xl">
          <h3 className="font-semibold text-gray-900 flex items-center gap-2"><Radar className="w-4 h-4 text-primary-600" />TechRadar</h3>
          <p className="text-sm text-gray-500 mt-1">
            Weekly, on {DAYS[data.schedule.weekday]} from {data.schedule.hour}:00, reads what the colleges’ employers publish on their own
            engineering blogs and newsrooms, and turns it into skills and project ideas for students. Up to {data.budget.companies_per_scan} companies
            a run, each at most every {data.budget.refresh_days} days. Following {data.followed} companies; {data.read} read so far.
          </p>
        </div>
        <span className={cn('px-2 py-0.5 rounded-full text-xs font-medium border', on ? 'bg-green-50 text-green-700 border-green-200' : 'bg-gray-100 text-gray-600 border-gray-200')}>
          {on ? 'Running weekly' : 'Stopped'}
        </span>
      </div>

      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={toggle} disabled={busy}
          className={cn('inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium border disabled:opacity-50',
            on ? 'border-gray-300 text-gray-700 hover:bg-gray-50' : 'bg-primary-600 border-primary-600 text-white hover:bg-primary-700')}>
          {on ? <PauseCircle className="w-4 h-4" /> : <PlayCircle className="w-4 h-4" />}{on ? 'Stop weekly scan' : 'Start weekly scan'}
        </button>
        <button type="button" onClick={scanNow} disabled={!!data.running || data.due_next.length === 0}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          <RefreshCw className={cn('w-4 h-4', data.running && 'animate-spin')} />{data.running ? 'Scanning…' : 'Scan now'}
        </button>
      </div>

      <p className="text-xs text-gray-500" aria-live="polite">
        {data.running ? `A scan started ${formatDateTime(data.running.started_at)} is running.`
          : last ? `Last run ${formatDateTime(last.started_at)}: ${last.status === 'failed' ? `failed${last.error ? ` (${last.error})` : ''}` : `${last.companies ?? 0} companies, ${last.new_count ?? 0} new items${last.error ? `; some companies failed: ${last.error}` : ''}`}.`
            : 'Never run.'}
        {data.due_next.length > 0 && ` Next up: ${data.due_next.slice(0, 5).join(', ')}${data.due_next.length > 5 ? '…' : ''}.`}
      </p>

      {data.recent.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-gray-800">Recent findings</h4>
          <p className="text-xs text-gray-500">Hide anything wrong or off-topic; students stop seeing it at once. Found {formatDate(data.recent[0].retrieved_at)} and earlier.</p>
          <TechRadarItems items={data.recent.map((d) => ({ ...d, title: `${d.company}: ${d.title}` }))} onHide={hide} />
        </div>
      )}
    </div>
  )
}
