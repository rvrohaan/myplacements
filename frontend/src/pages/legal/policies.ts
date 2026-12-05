/**
 * Facts the compliance pages share, in a module of their own.
 *
 * Separate from legal.tsx because the marketing shell needs the footer links
 * and legal.tsx needs the marketing shell — keeping the data here keeps those
 * two from importing each other in a circle.
 */

/** Who operates the service. Printed on all four pages; change it here only. */
export const OPERATOR = {
  name: 'MyMedhaAITechnologies',
  location: 'Bengaluru, Karnataka, India',
  email: 'help@myjobcoach.in',
}

/** Shown as "Effective date" on each policy. Bump when the wording changes. */
export const EFFECTIVE_DATE = '5 December 2026'

/** The footer links, in the order the pages list them. */
export const POLICY_LINKS = [
  { to: '/privacy', label: 'Privacy Policy' },
  { to: '/terms', label: 'Terms & Conditions' },
  { to: '/refund', label: 'Refund & Cancellation Policy' },
  { to: '/contact', label: 'Contact Us' },
]
