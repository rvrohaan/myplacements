import { useEffect, useState } from 'react'
import { Radar } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { apiError } from '@/pages/portal/coach-ui'

interface Setting { allowed: boolean; students_opted_in: number }

/** Leadership's switch: may this college's students make themselves findable
 *  by employers on the open recruiter portal? Each student still opts in. */
export default function OpenRecruitersSetting() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<Setting | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<Setting>('/colleges/current/open-recruiters').then((r) => setData(r.data)).catch(() => setData(null))
  }, [])

  if (!data) return null

  const toggle = async () => {
    const allowed = !data.allowed
    if (!allowed && data.students_opted_in > 0 && !(await confirm({
      title: 'Hide your students from outside recruiters?',
      message: `${data.students_opted_in} student${data.students_opted_in === 1 ? ' has' : 's have'} chosen to be found. They disappear from search straight away; their choice is kept if you switch this back on.`,
      confirmLabel: 'Hide them', tone: 'danger',
    }))) return
    setBusy(true)
    try {
      const { data: res } = await api.put<Setting>('/colleges/current/open-recruiters', { allowed })
      setData(res)
      toast.success(allowed ? 'Students can now choose to be found by recruiters' : 'Students are hidden from outside recruiters')
    } catch (e) {
      toast.error(apiError(e, 'Could not change this setting.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="bg-white rounded-xl border border-gray-200 px-4 py-3 flex items-center gap-3">
      <Radar className="w-5 h-5 text-primary-600 shrink-0" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-gray-900">Outside recruiters</p>
        <p className="text-xs text-gray-500">
          {data.allowed
            ? `Students may choose to be found by employers on MyPlacement.AI's recruiter portal. ${data.students_opted_in} have.`
            : 'Off: your students can’t be found by employers outside your own drives.'}
        </p>
      </div>
      <button type="button" role="switch" aria-checked={data.allowed} aria-label="Let students be found by outside recruiters"
        disabled={busy} onClick={toggle}
        className={cn('relative inline-flex h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-50',
          data.allowed ? 'bg-primary-600' : 'bg-gray-300')}>
        <span className={cn('inline-block h-5 w-5 rounded-full bg-white shadow transform transition-transform mt-0.5',
          data.allowed ? 'translate-x-5' : 'translate-x-0.5')} />
      </button>
    </div>
  )
}
