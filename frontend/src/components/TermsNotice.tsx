import { Link } from 'react-router-dom'

/**
 * The line under every sign-in button: signing in accepts our terms.
 *
 * Shared so both sign-in screens (the self-serve student/recruiter portals and
 * the college portals) word it identically. /terms is registered on every host,
 * so this link resolves wherever the screen is shown.
 */
export default function TermsNotice({ className = '' }: { className?: string }) {
  return (
    <p className={`text-xs text-center text-gray-400 ${className}`}>
      By signing in you accept MyJobCoach&rsquo;s{' '}
      <Link to="/terms" className="underline hover:text-gray-200">
        Terms &amp; Conditions
      </Link>
      .
    </p>
  )
}
