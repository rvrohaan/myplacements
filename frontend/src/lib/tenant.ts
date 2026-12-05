// Tenant (college) is identified by the subdomain, e.g. rit.myjobcoach.in.
// The backend reads this from the Host header in production, but the Vite dev
// proxy rewrites Host to localhost, so we also send it explicitly as X-Tenant
// (see lib/api.ts) derived from the value computed here.

// Hosts that never carry a tenant subdomain.
const BARE_HOSTS = new Set(['localhost', '127.0.0.1', '0.0.0.0'])

// Subdomains that never identify a tenant college. 'www' is an alias of the
// apex marketing site, so it resolves to no tenant (like the bare apex).
const NON_TENANT_SUBDOMAINS = new Set(['www'])

// Reserved subdomain for the platform console (admin.myjobcoach.in), where
// super_admins sign in. Not a college.
export const ADMIN_SUBDOMAIN = 'admin'

// Reserved subdomain for students who belong to no college
// (students.myjobcoach.in). Mirrors STUDENT_SUBDOMAIN in backend config.
export const STUDENT_SUBDOMAIN = 'students'

/** True on the independent-student portal (students.*). */
export function isStudentHost(host?: string): boolean {
  return getSubdomain(host) === STUDENT_SUBDOMAIN
}

/** This site's domain with no subdomain on the front: myjobcoach.in in
 *  production, localhost in development.
 *
 *  Drops a leading `www.` (the apex forwards to www, and
 *  `rit.www.myjobcoach.in` does not exist) and then the tenant or reserved
 *  subdomain, if there is one. */
function apexHost(): string {
  const bare = window.location.hostname.replace(/^www\./, '')
  const sub = getSubdomain(bare)
  // rit.myjobcoach.in -> myjobcoach.in; rit.localhost -> localhost; apex stays.
  return sub ? bare.slice(sub.length + 1) : bare
}

/** `<sub>.<this site's domain><path>`, for a link to another host.
 *
 *  Built on the apex rather than the current hostname, because these links are
 *  no longer only on the marketing site: the sign-in pages and the policy pages
 *  carry the same nav on every host. From students.myjobcoach.in or
 *  aditya.myjobcoach.in, `${sub}.${hostname}` would read
 *  students.students.myjobcoach.in, which has no DNS record or certificate.
 *  Keeps the port in development. */
function siblingUrl(sub: string, path: string): string {
  const { protocol, port } = window.location
  return `${protocol}//${sub}.${apexHost()}${port ? `:${port}` : ''}${path}`
}

/** The independent-student portal's address, for links from the marketing site. */
export function studentPortalUrl(path = '/signup'): string {
  return siblingUrl(STUDENT_SUBDOMAIN, path)
}

/** A college's own portal (rit.myjobcoach.in), for links from the marketing site. */
export function collegePortalUrl(code: string, path = '/login'): string {
  return siblingUrl(code, path)
}

/** The bare domain a college portal hangs off, for display (myjobcoach.in).
 *  Same rule as the links themselves, so the hint under a search result reads
 *  `aditya.myjobcoach.in` wherever Find Portal is opened from. */
export function portalBaseDomain(): string {
  return apexHost()
}

/** The apex marketing site (myjobcoach.in<path>), from wherever we are now.
 *  A college portal and the self-serve portals are separate hosts, so a link
 *  to a landing-page section has to cross to the apex rather than stay put. */
export function apexUrl(path = '/'): string {
  const { protocol, port } = window.location
  return `${protocol}//${apexHost()}${port ? `:${port}` : ''}${path}`
}

// Reserved subdomain for employers' HR (recruiters.myjobcoach.in). Mirrors
// RECRUITER_SUBDOMAIN in backend config.
export const RECRUITER_SUBDOMAIN = 'recruiters'

/** True on the open recruiter portal (recruiters.*). */
export function isRecruiterHost(host?: string): boolean {
  return getSubdomain(host) === RECRUITER_SUBDOMAIN
}

/** The recruiter portal's address, for links from the marketing site. */
export function recruiterPortalUrl(path = '/signup'): string {
  return siblingUrl(RECRUITER_SUBDOMAIN, path)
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
  // rit.localhost -> ["rit", "localhost"]; rit.myjobcoach.in -> ["rit", ...]
  let sub: string | null = null
  if (h.endsWith('.localhost')) {
    sub = parts[0] || null
  } else if (parts.length >= 3) {
    // Apex (myjobcoach.in) has no tenant; a real subdomain has an extra label.
    // Anything with 3+ labels (rit.myjobcoach.in) takes the leftmost as tenant.
    sub = parts[0] || null
  }
  // 'www' is the marketing site, not a college tenant.
  if (sub && NON_TENANT_SUBDOMAINS.has(sub)) return null
  return sub
}
