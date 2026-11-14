import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Radar } from 'lucide-react'
import api from '@/lib/api'
import type { MyVisibility } from '@/types'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from './coach-ui'

/**
 * "Let recruiters find me": the student's switch for the open recruiter
 * portal, what turning it on shares, and which companies have looked.
 */
export default function Visibility() {
  const toast = useToast()
  const [data, setData] = useState<MyVisibility | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<MyVisibility>('/portal/me/visibility')
      .then((r) => setData(r.data))
      .catch((e) => setError(apiError(e, 'Could not load this setting.')))
  }, [])

  const set = async (open: boolean) => {
    setBusy(true)
    try {
      const { data: res } = await api.put<MyVisibility>('/portal/me/visibility', { open })
      setData(res)
      toast.success(open ? 'Recruiters can now find you' : 'You’re hidden from recruiters')
    } catch (e) {
      toast.error(apiError(e, 'Could not change this setting.'))
    } finally {
      setBusy(false)
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!data) return <div className="text-sm text-gray-400">Loading…</div>

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Radar className="w-6 h-6 text-primary-600" />Get found by recruiters
        </h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Companies hiring on MyPlacement.AI search for students by skill. We check every company before it can search.
        </p>
      </div>

      <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="font-medium text-gray-900">Let recruiters find me</p>
            <p className="text-sm text-gray-500 mt-0.5">
              {!data.allowed ? 'Your college hasn’t turned this on. Ask your placement office if you’d like it.'
                : data.open ? `On since ${data.since ? formatDate(data.since) : 'today'}. Turn it off any time; it takes effect at once.`
                  : 'Off. Recruiters can’t find you.'}
            </p>
          </div>
          <button type="button" role="switch" aria-checked={data.open} aria-label="Let recruiters find me"
            disabled={busy || (!data.allowed && !data.open)} onClick={() => set(!data.open)}
            className={cn('relative inline-flex h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-50',
              data.open ? 'bg-primary-600' : 'bg-gray-300')}>
            <span className={cn('inline-block h-5 w-5 rounded-full bg-white shadow transform transition-transform mt-0.5',
              data.open ? 'translate-x-5' : 'translate-x-0.5')} />
          </button>
        </div>
        <div className="text-sm text-gray-700 bg-gray-50 rounded-lg p-4 space-y-1.5">
          <p className="font-medium text-gray-800">What recruiters see</p>
          <p>In search: your degree, field, graduation year, college and skills, marked by how they’re backed. Not your name.</p>
          <p>If a company opens your profile: your name, email, resume, skills, projects, internships, certifications, training and practice scores.
            Your CGPA and LinkedIn/GitHub only if you show them on your <Link to="/portal/passport" className="text-primary-600 hover:underline">passport</Link>.</p>
          {!data.has_resume && (
            <p className="text-amber-700">You haven’t uploaded a resume yet. <Link to="/portal/resume" className="underline">Add one</Link> so recruiters can see it.</p>
          )}
        </div>
      </section>

      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <h2 className="font-semibold text-gray-800">Companies that opened your profile</h2>
        {data.viewed_by.length === 0 ? (
          <p className="text-sm text-gray-500 mt-2">None yet.</p>
        ) : (
          <ul className="mt-2 divide-y divide-gray-100 text-sm">
            {data.viewed_by.map((v, i) => (
              <li key={`${v.company}-${i}`} className="py-2 flex justify-between gap-2">
                <span className="text-gray-800">{v.company}</span>
                <span className="text-gray-500">{formatDate(v.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
