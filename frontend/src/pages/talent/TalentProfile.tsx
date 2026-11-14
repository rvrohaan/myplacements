import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Building2, Mail, Star } from 'lucide-react'
import api from '@/lib/api'
import type { TalentProfile as Profile } from '@/types'
import { cn } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'
import PassportView from '@/pages/portal/PassportView'
import { inputClass } from '@/pages/mentoring/mentoring-ui'
import { useTalent } from './TalentLayout'

/** One student in full. Opening it the first time uses one of the company's
 *  monthly profile views; the server decides, and says so if none are left. */
export default function TalentProfile() {
  const { id } = useParams()
  const { refresh } = useTalent()
  const toast = useToast()
  const [data, setData] = useState<Profile | null>(null)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  // Opening spends a view; React's dev double-run must not ask twice.
  const asked = useRef<string | null>(null)

  useEffect(() => {
    if (asked.current === id) return
    asked.current = id ?? null
    api.get<Profile>(`/talent/students/${id}`)
      .then((r) => { setData(r.data); setNote(r.data.note ?? ''); refresh() })
      .catch((e) => setError(apiError(e, 'Could not open this profile.')))
  }, [id, refresh])

  const saveShortlist = async (on: boolean) => {
    if (!data) return
    try {
      if (on) await api.put(`/talent/shortlist/${data.id}`, { note: note.trim() || null })
      else await api.delete(`/talent/shortlist/${data.id}`)
      setData({ ...data, shortlisted: on })
      toast.success(on ? 'Saved to your shortlist' : 'Removed from your shortlist')
    } catch (e) {
      toast.error(apiError(e, 'Could not update the shortlist.'))
    }
  }

  return (
    <div className="space-y-4">
      <Link to="/talent" className="inline-flex items-center gap-1 text-sm text-primary-600 hover:underline">
        <ArrowLeft className="w-4 h-4" />Back to search
      </Link>
      {error && (
        <div className="space-y-2">
          <ErrorNote text={error} />
          {error.includes('profiles') && <Link to="/talent/plan" className="text-sm text-primary-600 hover:underline">See plans</Link>}
        </div>
      )}
      {!data && !error && <div className="text-sm text-gray-400">Opening…</div>}
      {data && (
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_18rem] gap-4 items-start">
          <div className="bg-white rounded-xl border border-gray-200 p-5">
            <PassportView data={data} heading="Candidate profile" />
          </div>
          <aside className="bg-white rounded-xl border border-gray-200 p-4 space-y-4 lg:sticky lg:top-4">
            <div>
              <p className="font-semibold text-gray-900">{data.name}</p>
              <p className="mt-0.5 flex items-center gap-1 text-sm text-gray-700">
                <Building2 className="w-3.5 h-3.5 shrink-0 text-gray-400" aria-hidden="true" />
                {data.college ?? 'Independent (no college)'}
              </p>
              <p className="text-xs text-gray-500">{[data.programme, data.branch].filter(Boolean).join(', ')} · {data.batch_year}</p>
            </div>
            {data.email && (
              <a href={`mailto:${data.email}`} className="flex items-center gap-2 text-sm text-primary-700 hover:underline break-all">
                <Mail className="w-4 h-4 shrink-0" aria-hidden="true" />{data.email}
              </a>
            )}
            <div className="space-y-2 border-t border-gray-100 pt-3">
              <label className="block">
                <span className="block text-xs font-medium text-gray-500 mb-1">Note for your team</span>
                <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={1000}
                  className={cn(inputClass, 'resize-y')} placeholder="e.g. Strong SQL, call for the analyst role" />
              </label>
              <div className="flex gap-2">
                <button type="button" onClick={() => saveShortlist(true)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-primary-600 text-white hover:bg-primary-700">
                  <Star className={cn('w-4 h-4', data.shortlisted && 'fill-current')} />{data.shortlisted ? 'Save note' : 'Shortlist'}
                </button>
                {data.shortlisted && (
                  <button type="button" onClick={() => saveShortlist(false)}
                    className="px-3 py-1.5 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50">Remove</button>
                )}
              </div>
            </div>
            <p className="text-[11px] text-gray-400">
              This student chose to be found by employers and can see that your company opened their profile.
            </p>
          </aside>
        </div>
      )}
    </div>
  )
}
