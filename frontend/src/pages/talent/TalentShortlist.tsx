import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Star, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import type { TalentShortlistEntry } from '@/types'
import { formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { apiError, ErrorNote } from '@/pages/portal/coach-ui'

/** The company's shortlist, shared by everyone on its account. */
export default function TalentShortlist() {
  const toast = useToast()
  const [rows, setRows] = useState<TalentShortlistEntry[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<TalentShortlistEntry[]>('/talent/shortlist')
      .then((r) => setRows(r.data))
      .catch((e) => setError(apiError(e, 'Could not load the shortlist.')))
  }, [])

  const remove = async (id: number) => {
    try {
      await api.delete(`/talent/shortlist/${id}`)
      setRows((r) => r && r.filter((x) => x.student_id !== id))
    } catch (e) {
      toast.error(apiError(e, 'Could not remove them.'))
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Shortlist</h1>
        <p className="text-sm text-gray-500 mt-1">Shared with everyone at your company on MyPlacement.AI.</p>
      </div>
      {error && <ErrorNote text={error} />}
      {rows && rows.length === 0 && (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center">
          <Star className="w-6 h-6 text-gray-300 mx-auto" aria-hidden="true" />
          <p className="mt-2 text-sm text-gray-600">Nobody yet. Star students from <Link to="/talent" className="text-primary-600 hover:underline">search</Link> to keep them here.</p>
        </div>
      )}
      {rows && rows.length > 0 && (
        <ul className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
          {rows.map((r) => (
            <li key={r.student_id} className="p-4 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                {r.available ? (
                  <Link to={`/talent/students/${r.student_id}`} className="font-medium text-gray-900 hover:text-primary-700">
                    {r.name ?? [r.programme, r.branch].filter(Boolean).join(', ')}
                  </Link>
                ) : (
                  <p className="font-medium text-gray-400">No longer available</p>
                )}
                <p className="text-xs text-gray-500">
                  {r.available ? `${r.college ?? 'Independent'} · ${[r.programme, r.branch].filter(Boolean).join(', ')} · Graduating ${r.graduation_year} · ` : 'They stopped sharing their profile. · '}
                  Added {formatDate(r.added_at)}
                </p>
                {r.note && <p className="mt-1 text-sm text-gray-700 whitespace-pre-line">{r.note}</p>}
              </div>
              <button type="button" onClick={() => remove(r.student_id)} aria-label="Remove from shortlist"
                className="p-1.5 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50">
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
