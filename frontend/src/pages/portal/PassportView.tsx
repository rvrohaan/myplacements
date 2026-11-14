import { BadgeCheck, Building2, UserRound, Sparkles, GraduationCap, FolderGit2, Briefcase, Award, Linkedin, Github, FileText, CalendarCheck, ExternalLink } from 'lucide-react'
import type { PassportData, PassportItem, PassportLevel } from '@/types'
import { cn, formatDate } from '@/lib/utils'

/** How a passport item is backed. The legend is printed on the page, because
 *  the distinction is the passport's whole point. */
export const LEVELS: Record<PassportLevel, { label: string; className: string; icon: typeof BadgeCheck; hint: string }> = {
  verified: { label: 'Verified', className: 'bg-green-50 text-green-700 border-green-200', icon: BadgeCheck, hint: 'Checked by the college: training it ran, or work its staff verified' },
  college: { label: 'College record', className: 'bg-blue-50 text-blue-700 border-blue-200', icon: Building2, hint: 'On the placement cell’s record' },
  assessed: { label: 'Assessed', className: 'bg-violet-50 text-violet-700 border-violet-200', icon: Sparkles, hint: 'Scored by MyPlacements' },
  self: { label: 'Self-declared', className: 'bg-gray-50 text-gray-600 border-gray-200', icon: UserRound, hint: 'The student’s own word' },
}

function Tag({ level }: { level: PassportLevel }) {
  const l = LEVELS[level]
  const Icon = l.icon
  return (
    <span className={cn('inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-medium', l.className)}>
      <Icon className="w-3 h-3" />{l.label}
    </span>
  )
}

function Section({ title, level, icon: Icon, children }: { title: string; level?: PassportLevel; icon: typeof BadgeCheck; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-800">
        <Icon className="w-4 h-4 text-primary-600" />{title}{level && <Tag level={level} />}
      </h2>
      {children}
    </section>
  )
}

export default function PassportView({ data, heading = 'Placement Passport' }: { data: PassportData; heading?: string }) {
  const order: PassportLevel[] = ['verified', 'college', 'self']
  const skills = [...data.skills].sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level))
  return (
    <article className="bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
      <header className="bg-gradient-to-br from-blue-600 to-cyan-500 text-white px-6 py-5">
        <p className="text-xs uppercase tracking-wider text-white/80">{heading}</p>
        <h1 className="text-2xl font-bold">{data.name}</h1>
        <p className="text-sm text-white/90">
          {data.branch} · Batch {data.batch_year}{data.college && ` · ${data.college}`}
        </p>
        {data.interests.length > 0 && (
          <p className="text-xs text-white/80 mt-1">Interested in: {data.interests.join(', ')}</p>
        )}
      </header>

      <div className="p-6 space-y-6">
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {data.academics && (
            <Stat label="CGPA" value={String(data.academics.cgpa)} level="college"
              note={data.academics.no_backlogs ? 'No active backlogs' : undefined} />
          )}
          {data.training_attendance != null && (
            <Stat label="Training attendance" value={`${data.training_attendance}%`} level="verified" />
          )}
          {data.mock_exams && (
            <Stat label="Mock exam average" value={`${data.mock_exams.average}%`} level="assessed"
              note={`${data.mock_exams.papers} paper${data.mock_exams.papers === 1 ? '' : 's'} marked by MyPlacements`} />
          )}
          {data.interview_practice && (
            <Stat label="Mock interview average" value={`${data.interview_practice.average}/100`} level="assessed"
              note={`${data.interview_practice.answers} AI-evaluated answer${data.interview_practice.answers === 1 ? '' : 's'}`} />
          )}
        </div>

        {skills.length > 0 && (
          <Section title="Skills" icon={GraduationCap}>
            <div className="flex flex-wrap gap-2">
              {skills.map((s) => (
                <span key={s.label} title={s.evidence || LEVELS[s.level].hint}
                  className={cn('inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-sm', LEVELS[s.level].className)}>
                  {s.level === 'verified' && <BadgeCheck className="w-3.5 h-3.5" />}
                  {s.label}
                </span>
              ))}
            </div>
          </Section>
        )}

        {data.training.length > 0 && (
          <Section title="Placement training completed" level="verified" icon={CalendarCheck}>
            <ul className="divide-y divide-gray-100 text-sm">
              {data.training.map((t) => (
                <li key={t.module} className="py-1.5 flex flex-wrap justify-between gap-2">
                  <span className="text-gray-800">{t.module}{t.category && <span className="text-gray-400"> · {t.category}</span>}</span>
                  <span className="text-gray-500 text-xs">
                    {t.attendance != null && `${t.attendance}% attendance`}
                    {t.score != null && ` · score ${t.score}`}
                    {t.completed_at && ` · ${formatDate(t.completed_at)}`}
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          {data.projects.length > 0 && (
            <Section title="Projects" icon={FolderGit2}><Items items={data.projects} /></Section>
          )}
          {data.internships.length > 0 && (
            <Section title="Internships" icon={Briefcase}><Items items={data.internships} /></Section>
          )}
          {data.certifications.length > 0 && (
            <Section title="Certifications" icon={Award}><Items items={data.certifications} /></Section>
          )}
        </div>

        {Object.keys(data.links).length > 0 && (
          <div className="flex flex-wrap gap-2">
            {data.links.linkedin && <LinkChip href={data.links.linkedin} icon={Linkedin} label="LinkedIn" />}
            {data.links.github && <LinkChip href={data.links.github} icon={Github} label="GitHub" />}
            {data.links.resume && <LinkChip href={data.links.resume} icon={FileText} label="Resume (PDF)" />}
          </div>
        )}

        <footer className="pt-4 border-t border-gray-100 space-y-2">
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {(['verified', 'college', 'assessed', 'self'] as PassportLevel[]).map((l) => (
              <span key={l} className="flex items-center gap-1.5 text-[11px] text-gray-500"><Tag level={l} />{LEVELS[l].hint}</span>
            ))}
          </div>
          {data.updated_at && <p className="text-[11px] text-gray-400">Last updated {formatDate(data.updated_at)} · via MyPlacements</p>}
        </footer>
      </div>
    </article>
  )
}

function Stat({ label, value, level, note }: { label: string; value: string; level: PassportLevel; note?: string }) {
  return (
    <div className="rounded-xl border border-gray-200 p-3">
      <div className="flex items-center justify-between gap-1 mb-1">
        <p className="text-xs text-gray-500">{label}</p>
        <Tag level={level} />
      </div>
      <p className="text-xl font-bold text-gray-900">{value}</p>
      {note && <p className="text-[11px] text-gray-400">{note}</p>}
    </div>
  )
}

/** Each item carries its own level: one verified project next to two the
 *  student only listed is exactly what a reader needs to see. */
function Items({ items }: { items: PassportItem[] }) {
  return (
    <ul className="space-y-2">
      {items.map((x, i) => (
        <li key={`${x.title}-${i}`} className="text-sm text-gray-700">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium text-gray-800">{x.title}</span>
            <Tag level={x.level} />
          </div>
          {(x.organisation || x.verified_on) && (
            <p className="text-xs text-gray-500">
              {x.organisation}{x.organisation && x.verified_on && ' · '}{x.verified_on && `verified ${formatDate(x.verified_on)}`}
            </p>
          )}
          {x.skills && x.skills.length > 0 && <p className="text-xs text-gray-500">{x.skills.join(' · ')}</p>}
          {x.url && (
            <a href={x.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-primary-600 hover:underline break-all">
              <ExternalLink className="w-3 h-3 shrink-0" />{x.url}
            </a>
          )}
        </li>
      ))}
    </ul>
  )
}

function LinkChip({ href, icon: Icon, label }: { href: string; icon: typeof Github; label: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:border-primary-300 text-sm text-gray-700">
      <Icon className="w-4 h-4" />{label}
    </a>
  )
}
