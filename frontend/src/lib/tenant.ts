// Tenant (college) is identified by the subdomain, e.g. rit.myplacements.in.
// The backend reads this from the Host header in production, but the Vite dev
// proxy rewrites Host to localhost, so we also send it explicitly as X-Tenant
// (see lib/api.ts) derived from the value computed here.

// Hosts that never carry a tenant subdomain.
const BARE_HOSTS = new Set(['localhost', '127.0.0.1', '0.0.0.0'])

// Subdomains that never identify a tenant college. 'www' is an alias of the
// apex marketing site, so it resolves to no tenant (like the bare apex).
const NON_TENANT_SUBDOMAINS = new Set(['www'])

// Reserved subdomain for the platform console (admin.myplacements.in), where
// super_admins sign in. Not a college.
export const ADMIN_SUBDOMAIN = 'admin'

// Reserved subdomain for students who belong to no college
// (students.myplacements.in). Mirrors STUDENT_SUBDOMAIN in backend config.
export const STUDENT_SUBDOMAIN = 'students'

/** True on the independent-student portal (students.*). */
export function isStudentHost(host?: string): boolean {
  return getSubdomain(host) === STUDENT_SUBDOMAIN
}

/** The independent-student portal's address, for links from the marketing
 *  site: student.<this site's domain>, keeping the port in development. */
export function studentPortalUrl(path = '/signup'): string {
  const { protocol, hostname, port } = window.location
  const base = hostname.replace(/^www\./, '')
  return `${protocol}//${STUDENT_SUBDOMAIN}.${base}${port ? `:${port}` : ''}${path}`
}

// Reserved subdomain for employers' HR (recruiters.myplacements.in). Mirrors
// RECRUITER_SUBDOMAIN in backend config.
export const RECRUITER_SUBDOMAIN = 'recruiters'

/** True on the open recruiter portal (recruiters.*). */
export function isRecruiterHost(host?: string): boolean {
  return getSubdomain(host) === RECRUITER_SUBDOMAIN
}

/** The recruiter portal's address, for links from the marketing site. */
export function recruiterPortalUrl(path = '/signup'): string {
  const { protocol, hostname, port } = window.location
  const base = hostname.replace(/^www\./, '')
  return `${protocol}//${RECRUITER_SUBDOMAIN}.${base}${port ? `:${port}` : ''}${path}`
}

/** True when the current page is the platform console (admin.*). */
export function isAdminHost(host?: string): boolean {
  return getSubdomain(host) === ADMIN_SUBDOMAIN
}

/** The college subdomain for the current page, or null on the apex/bare host. */
export function getSubdomain(host: string = window.location.hostname): string | null {
  const h = host.split(':', 1)[0].trim().toLowerCase()
  if (!h || BARE_HOSTS.has(h)) return null

  const parts = h.split('.')
  // rit.localhost -> ["rit", "localhost"]; rit.myplacements.in -> ["rit", ...]
  let sub: string | null = null
  if (h.endsWith('.localhost')) {
    sub = parts[0] || null
  } else if (parts.length >= 3) {
    // Apex (myplacements.in) has no tenant; a real subdomain has an extra label.
    // Anything with 3+ labels (rit.myplacements.in) takes the leftmost as tenant.
    sub = parts[0] || null
  }
  // 'www' is the marketing site, not a college tenant.
  if (sub && NON_TENANT_SUBDOMAINS.has(sub)) return null
  return sub
}
