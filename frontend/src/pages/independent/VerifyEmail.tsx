import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { apiError } from '@/pages/portal/coach-ui'
import AuthCard from './AuthCard'
import { selfServePortal } from './portal'

/** Where the emailed link lands: confirm, sign in, go to the portal. */
export default function VerifyEmail() {
  const { token = '' } = useParams()
  const navigate = useNavigate()
  const verifyEmail = useAuthStore((s) => s.verifyEmail)
  const [error, setError] = useState('')
  // A link works once; React's dev double-run must not spend it twice.
  const ran = useRef(false)

  useEffect(() => {
    if (ran.current) return
    ran.current = true
    const portal = selfServePortal()
    verifyEmail(token, portal.kind)
      .then(() => navigate(portal.home, { replace: true }))
      .catch((e) => setError(apiError(e, 'This link is invalid or has expired.')))
  }, [token, verifyEmail, navigate])

  return (
    <AuthCard title={error ? 'That link didn’t work' : 'Confirming your email…'}>
      {error ? (
        <>
          <p className="text-sm text-gray-600">{error}</p>
          <p className="mt-4 text-sm text-gray-500">
            If you already confirmed, just <Link to="/login" className="text-primary-600 hover:underline">sign in</Link>.
            Otherwise sign in and choose “Send the link again”.
          </p>
        </>
      ) : <p className="text-sm text-gray-500">One moment.</p>}
    </AuthCard>
  )
}
