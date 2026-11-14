import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { SquareUser } from 'lucide-react'
import api from '@/lib/api'
import type { PassportData } from '@/types'
import PassportView from './PassportView'

/** The recruiter's view of a shared passport. Public: no session, no nav, the
 *  token in the URL is the credential. */
export default function PublicPassport() {
  const { token } = useParams()
  const [data, setData] = useState<PassportData | null>(null)
  const [missing, setMissing] = useState(false)

  useEffect(() => {
    document.title = 'Placement Passport'
    api.get<PassportData>(`/passport/${token}`)
      .then((r) => {
        setData(r.data)
        if (r.data.name) document.title = `${r.data.name} · Placement Passport`
      })
      .catch(() => setMissing(true))
  }, [token])

  return (
    <div className="min-h-screen bg-gray-50 px-4 py-8">
      <div className="max-w-3xl mx-auto">
        {missing ? (
          <div className="bg-white rounded-2xl border border-gray-200 p-10 text-center space-y-2">
            <SquareUser className="w-8 h-8 text-gray-300 mx-auto" />
            <p className="font-medium text-gray-800">This passport link isn't available</p>
            <p className="text-sm text-gray-500">It may have been turned off or replaced by the student. Ask them for a new link.</p>
          </div>
        ) : data ? (
          <PassportView data={data} />
        ) : (
          <p className="text-center py-20 text-gray-400">Loading...</p>
        )}
      </div>
    </div>
  )
}
