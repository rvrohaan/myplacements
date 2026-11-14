import { isRecruiterHost } from '@/lib/tenant'

/**
 * The two portals where people sign themselves up - students with no college
 * (students.*) and employers' HR (recruiters.*) - share their sign-in, email
 * confirmation and password-reset pages. This is everything that differs.
 */
export interface SelfServePortal {
  kind: 'student' | 'employer'
  /** Under the logo: who the portal is for. */
  audience: string
  /** Where a signed-in account lands. */
  home: string
  signInSubtitle: string
  /** A pointer for someone on the wrong portal. */
  elsewhere: string
}

export function selfServePortal(): SelfServePortal {
  if (isRecruiterHost()) {
    return {
      kind: 'employer',
      audience: 'For recruiters',
      home: '/talent',
      signInSubtitle: 'Sign in to find students by their skills',
      elsewhere: 'Hiring through a college that uses MyPlacement.AI? Use the sign-in its placement office sent you.',
    }
  }
  return {
    kind: 'student',
    audience: 'For students',
    home: '/portal',
    signInSubtitle: 'Sign in to your student account',
    elsewhere: 'Studying at a college that uses MyPlacement.AI? Sign in on your college’s own portal with your roll number instead.',
  }
}
