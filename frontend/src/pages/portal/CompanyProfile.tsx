import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft, Briefcase, Building2, Crosshair, ExternalLink, Globe, GraduationCap, Lock, Mail, MapPin, Newspaper,
  Rocket, Share2, ShieldAlert, ShieldCheck, Users,
} from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { apiError, ErrorNote } from './coach-ui'
import { AllowanceNote, type DirectoryAccess } from './CompanyDirectory'
import HiringPatterns from './HiringPatterns'

/** One employer's page in the company directory. */

interface Development {
  id: number
  title: string
  summary: string | null
  source_url: string
  source_name: string | null
  published_on: string | null
  skills: string[]
  suggested_project: string | null
}

interface Opening {
  id: number
  role_title: string | null
  lead_type: 'job' | 'internship'
  location: string | null
  compensation: string | null
  source_name: string | null
  source_url: string | null
  posted_at: string | null
  posted_label: string | null
}

type ChannelKind = 'campus_programme' | 'job_portal' | 'internship' | 'social' | 'email' | 'fraud_notice'

interface Channel {
  kind: ChannelKind
  label: string
  url?: string
  email?: string
  note?: string
}

const CHANNEL_ICON: Record<ChannelKind, typeof Globe> = {
  campus_programme: GraduationCap,
  job_portal: Briefcase,
  internship: Rocket,
  social: Share2,
  email: Mail,
  fraud_notice: ShieldAlert,
}

type OnCampus = { company_id: number; open_roles: number; upcoming_drives: number } | null

/** What comes back once this month's allowance is spent: the list card only. */
interface LockedProfile {
  locked: true
  id: number
  name: string
  sector: string | null
  headquarters: string | null
  locations: string | null
  about: string | null
  message: string
  access: DirectoryAccess
  on_campus: OnCampus
}

interface Profile {
  locked: false
  access: DirectoryAccess
  id: number
  name: string
  sector: string | null
  about: string | null
  products_services: string | null
  headquarters: string | null
  locations: string | null
  size: string | null
  tech_stack: string | null
  website: string | null
  careers_url: string | null
  engineering_blog_url: string | null
  recruitment_channels: Channel[]
  official_domain: string | null
  developments: Development[]
  openings: Opening[]
  on_campus: OnCampus
}

const list = (s: string | null) => (s ?? '').split(',').map((x) => x.trim()).filter(Boolean)
const host = (url: string) => url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')

export default function CompanyProfile() {
  const { id } = useParams()
  const independent = !useAuthStore((s) => s.user?.college_id)
  const [p, setP] = useState<Profile | LockedProfile | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setP(null)
    setError('')
    api.get<Profile | LockedProfile>(`/portal/directory/${id}`)
      .then((r) => setP(r.data))
      .catch((e) => setError(apiError(e, 'Could not load this company.')))
  }, [id])

  const back = (
    <Link to="/portal/companies" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800">
      <ArrowLeft className="w-4 h-4" aria-hidden="true" />All companies
    </Link>
  )
  if (error) return <div className="space-y-4">{back}<ErrorNote text={error} /></div>
  if (!p) return <div className="space-y-4">{back}<p className="text-sm text-gray-400">Loading…</p></div>
  if (p.locked) return <Locked p={p} back={back} />

  const target = p.on_campus
    ? `/portal/employers?company=${p.on_campus.company_id}`
    : `/portal/employers?${new URLSearchParams({ company_name: p.name })}`
  const links = [
    p.careers_url && { href: p.careers_url, label: 'Careers page', icon: Briefcase, primary: true },
    p.website && { href: p.website, label: host(p.website), icon: Globe, primary: false },
    p.engineering_blog_url && { href: p.engineering_blog_url, label: 'Engineering blog', icon: Newspaper, primary: false },
  ].filter(Boolean) as { href: string; label: string; icon: typeof Globe; primary: boolean }[]

  return (
    <div className="space-y-5">
      {back}

      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <div className="w-11 h-11 rounded-lg bg-primary-50 text-primary-600 flex items-center justify-center shrink-0">
              <Building2 className="w-5 h-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h1 className="text-2xl font-bold text-gray-900">{p.name}</h1>
              <p className="text-sm text-gray-500 mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5">
                {p.sector && <span>{p.sector}</span>}
                {p.headquarters && <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5" aria-hidden="true" />HQ {p.headquarters}</span>}
                {p.size && <span className="inline-flex items-center gap-1"><Users className="w-3.5 h-3.5" aria-hidden="true" />{/\d/.test(p.size) ? `${p.size} people` : p.size}</span>}
              </p>
            </div>
          </div>
          <Link to={target} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-primary-200 text-primary-700 bg-primary-50 hover:bg-primary-100 text-sm font-medium">
            <Crosshair className="w-4 h-4" aria-hidden="true" />See how ready I am
          </Link>
        </div>

        {p.about && <p className="text-sm text-gray-700 mt-4 max-w-3xl whitespace-pre-line">{p.about}</p>}

        {links.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-4">
            {links.map((l) => (
              <a key={l.href} href={l.href} target="_blank" rel="noopener noreferrer"
                className={cn('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium',
                  l.primary ? 'bg-primary-600 hover:bg-primary-700 text-white' : 'border border-gray-200 text-gray-700 hover:bg-gray-50')}>
                <l.icon className="w-3.5 h-3.5" aria-hidden="true" />{l.label}<ExternalLink className="w-3 h-3 opacity-70" aria-hidden="true" />
              </a>
            ))}
          </div>
        )}
      </section>

      {p.on_campus && (
        <section className="rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-900">
          Your college works with {p.name}
          {p.on_campus.open_roles + p.on_campus.upcoming_drives > 0
            ? <>: {p.on_campus.open_roles} open {p.on_campus.open_roles === 1 ? 'role' : 'roles'}, {p.on_campus.upcoming_drives} upcoming {p.on_campus.upcoming_drives === 1 ? 'drive' : 'drives'}. </>
            : '. '}
          <Link to="/portal/drives" className="font-medium underline">See Jobs & Drives</Link>
        </section>
      )}
      {p.on_campus && <HiringPatterns companyId={p.on_campus.company_id} />}

      <ApplyOfficially p={p} />

      <div className="grid gap-5 md:grid-cols-2">
        <Facts title="Products and services" items={list(p.products_services)} />
        <Facts title="Locations in India" items={list(p.locations)} />
        <Facts title="Technology" items={list(p.tech_stack)} />
      </div>

      <section className="space-y-3">
        <h2 className="font-semibold text-gray-900">Openings we’ve found</h2>
        {p.openings.length === 0 ? (
          <p className="text-sm text-gray-500">
            None in the last two months.{p.careers_url ? ' Their careers page lists everything they’re hiring for.' : ''}
            {independent && <> See all <Link to="/portal/openings" className="text-primary-600 hover:underline">job openings</Link>.</>}
          </p>
        ) : (
          <ul className="space-y-2">
            {p.openings.map((o) => (
              <li key={o.id} className="bg-white rounded-lg border border-gray-200 p-3 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-900">{o.role_title ?? 'Opening'}
                    <span className="ml-2 text-[11px] font-normal text-gray-500">{o.lead_type === 'internship' ? 'Internship' : 'Job'}</span>
                  </p>
                  <p className="text-xs text-gray-500">
                    {[o.location, o.compensation, (o.posted_label || o.posted_at) && `Posted ${o.posted_label ?? formatDate(o.posted_at!)}`].filter(Boolean).join(' · ')}
                  </p>
                </div>
                {o.source_url && (
                  <a href={o.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm text-primary-600 hover:underline">
                    View{o.source_name ? ` on ${o.source_name}` : ''}<ExternalLink className="w-3 h-3" aria-hidden="true" />
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {p.developments.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold text-gray-900">What they’re building</h2>
          <ul className="space-y-2">
            {p.developments.map((d) => (
              <li key={d.id} className="bg-white rounded-lg border border-gray-200 p-3">
                <a href={d.source_url} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-gray-900 hover:text-primary-700">
                  {d.title} <ExternalLink className="inline w-3 h-3 opacity-60" aria-hidden="true" />
                </a>
                <p className="text-xs text-gray-500">{[d.source_name, d.published_on && formatDate(d.published_on)].filter(Boolean).join(' · ')}</p>
                {d.summary && <p className="text-sm text-gray-600 mt-1">{d.summary}</p>}
                {d.skills.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2">
                    {d.skills.map((s) => <span key={s} className="px-1.5 py-0.5 rounded bg-gray-100 text-[11px] text-gray-700">{s}</span>)}
                  </div>
                )}
                {d.suggested_project && <p className="text-xs text-gray-600 mt-2"><span className="font-medium">Project idea:</span> {d.suggested_project}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <AllowanceNote access={p.access} />

      <p className="text-xs text-gray-400">
        Compiled from the company’s official pages and kept up to date by MyPlacements. Apply only through the company’s own careers page.
      </p>
    </div>
  )
}

/**
 * The company's own ways in, and how to tell them from a fake offer. Shown
 * whenever there is anything to say: even with no channels on file, the
 * company's domain is what a genuine email comes from.
 */
function ApplyOfficially({ p }: { p: Profile }) {
  const channels = p.recruitment_channels.filter((c) => c.kind !== 'fraud_notice')
  const fraud = p.recruitment_channels.find((c) => c.kind === 'fraud_notice')
  if (!channels.length && !p.careers_url && !p.official_domain) return null
  const site = (url: string) => host(url).split('/')[0]
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
      <h2 className="font-semibold text-gray-900">How to apply officially</h2>
      {(channels.length > 0 || p.careers_url) && (
        <ul className="divide-y divide-gray-100">
          {p.careers_url && (
            <ChannelRow icon={Briefcase} label="Careers page" href={p.careers_url} detail={site(p.careers_url)}
              note="Every opening they advertise, and where to apply for it." />
          )}
          {channels.map((c) => (
            <ChannelRow key={c.url ?? c.email} icon={CHANNEL_ICON[c.kind]} label={c.label} note={c.note}
              href={c.url ?? `mailto:${c.email}`} detail={c.email ?? site(c.url!)} />
          ))}
        </ul>
      )}
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-sm text-amber-900 flex gap-2">
        <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" aria-hidden="true" />
        <div className="space-y-1">
          <p>
            Genuine employers don’t charge a fee to apply, take a test, interview or join.
            {p.official_domain && <> A real email from {p.name} comes from an address ending in <span className="font-medium">@{p.official_domain}</span> or a subdomain of it, not Gmail or a look-alike domain.</>}
          </p>
          {fraud?.url && (
            <a href={fraud.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-amber-900 underline">
              {p.name}’s own warning about fake offers<ExternalLink className="w-3 h-3" aria-hidden="true" />
            </a>
          )}
        </div>
      </div>
    </section>
  )
}

function ChannelRow({ icon: Icon, label, href, detail, note }: {
  icon: typeof Globe; label: string; href: string; detail: string; note?: string | null
}) {
  return (
    <li className="py-2.5 first:pt-0 last:pb-0 flex items-start gap-3">
      <Icon className="w-4 h-4 text-primary-600 mt-0.5 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <a href={href} target={href.startsWith('mailto:') ? undefined : '_blank'} rel="noopener noreferrer"
          className="text-sm font-medium text-gray-900 hover:text-primary-700 inline-flex items-center gap-1">
          {label}{!href.startsWith('mailto:') && <ExternalLink className="w-3 h-3 opacity-60" aria-hidden="true" />}
        </a>
        <p className="text-xs text-gray-500 break-all">{detail}</p>
        {note && <p className="text-xs text-gray-600 mt-0.5">{note}</p>}
      </div>
    </li>
  )
}

function Locked({ p, back }: { p: LockedProfile; back: React.ReactNode }) {
  return (
    <div className="space-y-5">
      {back}
      <section className="bg-white rounded-xl border border-gray-200 p-5">
        <h1 className="text-2xl font-bold text-gray-900">{p.name}</h1>
        <p className="text-sm text-gray-500 mt-0.5 flex flex-wrap gap-x-3">
          {p.sector && <span>{p.sector}</span>}
          {(p.locations || p.headquarters) && <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5" aria-hidden="true" />{p.locations || p.headquarters}</span>}
        </p>
        {p.about && <p className="text-sm text-gray-700 mt-3 max-w-3xl">{p.about}</p>}
      </section>
      <section className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-center">
        <Lock className="w-6 h-6 text-amber-600 mx-auto mb-2" aria-hidden="true" />
        <p className="text-sm text-amber-900 max-w-xl mx-auto">{p.message}</p>
        <p className="text-xs text-amber-800 mt-1">The full profile has their careers page, products, locations, technology and current openings.</p>
        {p.access.plan !== 'gold' && (
          <Link to="/portal/subscription" className="inline-flex mt-3 px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
            See plans
          </Link>
        )}
      </section>
      {p.on_campus && (
        <p className="text-sm text-gray-600">
          Your college works with {p.name}. Its drives are under <Link to="/portal/drives" className="text-primary-600 hover:underline">Jobs & Drives</Link>.
        </p>
      )}
      {p.on_campus && <HiringPatterns companyId={p.on_campus.company_id} />}
    </div>
  )
}

function Facts({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4">
      <h2 className="text-sm font-semibold text-gray-900 mb-2">{title}</h2>
      <div className="flex flex-wrap gap-1.5">
        {items.map((i) => <span key={i} className="px-2 py-0.5 rounded-full bg-gray-100 text-xs text-gray-700">{i}</span>)}
      </div>
    </section>
  )
}
