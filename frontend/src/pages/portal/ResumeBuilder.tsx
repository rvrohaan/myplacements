import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowDown, ArrowLeft, ArrowUp, Camera, CheckCircle2, Download, FileCheck2, Lock, Pencil, Plus, Save, Sparkles,
  Trash2, Trophy, X,
} from 'lucide-react'
import api from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm'
import { useAuthStore } from '@/store/authStore'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * The resume builder. Starts pre-filled from the profile; projects,
 * internships, certifications and the rest come straight from Achievements and
 * stay in step with it. Downloads as a plain, text-based PDF, can become the
 * resume sent with drive applications, and can be saved each semester.
 */

interface Contact { email: string; phone: string; location: string; linkedin: string; github: string; portfolio: string }
interface Education { institution: string; degree: string; field: string; start: string; end: string; score: string; details: string }
interface SkillGroup { group: string; items: string[] }
interface Extra { title: string; items: string[] }
type SectionKey = 'summary' | 'education' | 'skills' | 'internship' | 'project' | 'competition' | 'certification' | 'publication' | 'extra'

interface Content {
  headline: string
  summary: string
  contact: Contact
  education: Education[]
  skills: SkillGroup[]
  extra: Extra[]
  hidden: number[]
  /** Achievement id -> the wording to print on this resume instead of its own. */
  descriptions: Record<string, string>
  achievement_order: number[]
  section_order: SectionKey[]
}

interface Item {
  id: number
  kind: SectionKey
  title: string
  organisation: string | null
  dates: string
  description: string | null
  skills: string[]
  url: string | null
}

interface EditorRow { id: number; kind: SectionKey; title: string; organisation: string | null; dates: string; status: string; included: boolean; description: string | null }
interface RoleSummary { id: number; role: string; company: string | null; created_at: string }
interface Variant extends RoleSummary { job_description: string | null; notes: { changes: string[]; gaps: string[] } }
interface Snapshot { id: number; label: string; semester: number | null; created_at: string; items: number }

interface View {
  content: Content
  pool: Item[]
  achievements: EditorRow[]
  snapshots: Snapshot[]
  semester: number | null
  snapshot_due: boolean
  resume_url: string | null
  variant?: Variant
  roles?: RoleSummary[]
  role_options?: { role: string; company: string | null }[]
  role_access?: { plan: 'free' | 'premium' | 'gold'; used: number; limit: number }
}

const BASE = '/portal/me/resume-builder'

const SECTION_LABEL: Record<SectionKey, string> = {
  summary: 'Summary',
  education: 'Education',
  skills: 'Skills',
  internship: 'Experience',
  project: 'Projects',
  competition: 'Achievements & Competitions',
  certification: 'Certifications',
  publication: 'Publications',
  extra: 'Your own sections',
}
const ACHIEVEMENT_KINDS: SectionKey[] = ['internship', 'project', 'competition', 'certification', 'publication']
const CONTACT_FIELDS: { key: keyof Contact; label: string; placeholder: string }[] = [
  { key: 'email', label: 'Email', placeholder: 'you@example.com' },
  { key: 'phone', label: 'Phone', placeholder: '+91 98xxxxxxxx' },
  { key: 'location', label: 'City', placeholder: 'Bengaluru' },
  { key: 'linkedin', label: 'LinkedIn', placeholder: 'linkedin.com/in/you' },
  { key: 'github', label: 'GitHub', placeholder: 'github.com/you' },
  { key: 'portfolio', label: 'Portfolio', placeholder: 'yoursite.dev' },
]
const EMPTY_EDU: Education = { institution: '', degree: '', field: '', start: '', end: '', score: '', details: '' }

async function downloadPdf(url: string, fallbackName: string) {
  const r = await api.get(url, { responseType: 'blob' })
  const disposition = String(r.headers['content-disposition'] ?? '')
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName
  const href = URL.createObjectURL(r.data as Blob)
  const a = document.createElement('a')
  a.href = href
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(href)
}

/** /portal/resume-builder/roles/:id - one role-specific version. */
export function RoleResumePage() {
  const { id } = useParams()
  return <ResumeBuilder key={id} roleId={Number(id)} />
}

export default function ResumeBuilder({ roleId }: { roleId?: number } = {}) {
  const url = roleId ? `${BASE}/roles/${roleId}` : BASE
  const navigate = useNavigate()
  const toast = useToast()
  const confirm = useConfirm()
  const name = useAuthStore((s) => s.user?.full_name ?? '')
  const [view, setView] = useState<View | null>(null)
  const [content, setContent] = useState<Content | null>(null)
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState<'' | 'save' | 'pdf' | 'use' | 'snap'>('')
  const [error, setError] = useState('')

  const take = (v: View) => {
    setView(v)
    setContent(v.content)
    setSaved(JSON.stringify(v.content))
  }

  useEffect(() => {
    api.get<View>(url).then((r) => take(r.data))
      .catch((e) => setError(apiError(e, 'Could not load your resume.')))
  }, [url])

  const dirty = !!content && JSON.stringify(content) !== saved
  const set = (patch: Partial<Content>) => setContent((c) => (c ? { ...c, ...patch } : c))

  const save = async (quiet = false) => {
    if (!content) return false
    if (!dirty) return true
    setBusy('save')
    try {
      const r = await api.put<View>(url, content)
      take(r.data)
      if (!quiet) toast.success('Resume saved')
      return true
    } catch (e) {
      toast.error(apiError(e, 'Could not save your resume.'))
      return false
    } finally {
      setBusy('')
    }
  }

  const download = async () => {
    if (!(await save(true))) return
    setBusy('pdf')
    try {
      await downloadPdf(`${url}/pdf`, 'Resume.pdf')
    } catch (e) {
      toast.error(apiError(e, 'Could not make the PDF.'))
    } finally {
      setBusy('')
    }
  }

  const useIt = async () => {
    if (view?.resume_url) {
      const ok = await confirm({
        title: 'Use this as your application resume?',
        message: 'Drives you apply to from now on get this resume instead of the one you have now. Applications you already sent keep the resume they were sent with.',
        confirmLabel: 'Use this resume',
        tone: 'primary',
      })
      if (!ok) return
    }
    if (!(await save(true))) return
    setBusy('use')
    try {
      const r = await api.post<{ resume_url: string }>(`${url}/use`)
      setView((v) => (v ? { ...v, resume_url: r.data.resume_url } : v))
      toast.success('This is now the resume sent with your applications')
    } catch (e) {
      toast.error(apiError(e, 'Could not set your resume.'))
    } finally {
      setBusy('')
    }
  }

  const snapshot = async () => {
    if (!(await save(true))) return
    setBusy('snap')
    try {
      const r = await api.post<{ snapshots: Snapshot[]; snapshot_due: boolean }>('/portal/me/resume-builder/snapshots', {})
      setView((v) => (v ? { ...v, ...r.data } : v))
      toast.success('Saved this version')
    } catch (e) {
      toast.error(apiError(e, 'Could not save this version.'))
    } finally {
      setBusy('')
    }
  }

  const removeSnapshot = async (s: Snapshot) => {
    const ok = await confirm({ title: `Delete “${s.label}”?`, message: 'This saved version is removed for good. Your current resume is not affected.', confirmLabel: 'Delete version', tone: 'danger' })
    if (!ok) return
    try {
      await api.delete(`/portal/me/resume-builder/snapshots/${s.id}`)
      setView((v) => (v ? { ...v, snapshots: v.snapshots.filter((x) => x.id !== s.id), snapshot_due: v.semester != null && s.semester === v.semester ? !v.snapshots.some((x) => x.id !== s.id && x.semester === v.semester) : v.snapshot_due } : v))
    } catch (e) {
      toast.error(apiError(e, 'Could not delete it.'))
    }
  }

  const removeVersion = async () => {
    if (!view?.variant) return
    const ok = await confirm({ title: `Delete the ${view.variant.role} version?`, message: 'This tailored resume is removed for good. Your main resume is not affected, and the use it took this month is not given back.', confirmLabel: 'Delete version', tone: 'danger' })
    if (!ok) return
    try {
      await api.delete(url)
      navigate('/portal/resume-builder')
    } catch (e) {
      toast.error(apiError(e, 'Could not delete it.'))
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!view || !content) return <p className="text-sm text-gray-400">Loading…</p>

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        {view.variant ? (
          <div>
            <Link to="/portal/resume-builder" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800">
              <ArrowLeft className="w-4 h-4" aria-hidden="true" />My main resume
            </Link>
            <h1 className="text-2xl font-bold text-gray-900 mt-1">
              {view.variant.role}{view.variant.company && <span className="text-gray-500 font-normal"> at {view.variant.company}</span>}
            </h1>
            <p className="text-sm text-gray-500 mt-1 max-w-2xl">
              Your resume, tailored for this role on {formatDate(view.variant.created_at)}. Edit it like your main one;
              changes here stay on this version.
            </p>
          </div>
        ) : (
          <div>
            <h1 className="text-2xl font-bold text-gray-900">My Resume</h1>
            <p className="text-sm text-gray-500 mt-1 max-w-2xl">
              Built from your profile and your <Link to="/portal/achievements" className="text-primary-600 hover:underline">Achievements</Link>.
              Add a project or internship there and it appears here. Keep it going from your first semester.
            </p>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <button onClick={() => save()} disabled={!dirty || !!busy} className={ghostBtn}>
            <Save className="w-4 h-4" aria-hidden="true" />{busy === 'save' ? 'Saving…' : dirty ? 'Save' : 'Saved'}
          </button>
          <button onClick={download} disabled={!!busy} className={ghostBtn}>
            <Download className="w-4 h-4" aria-hidden="true" />{busy === 'pdf' ? 'Making PDF…' : 'Download PDF'}
          </button>
          <button onClick={useIt} disabled={!!busy} className={primaryBtn}>
            <FileCheck2 className="w-4 h-4" aria-hidden="true" />{busy === 'use' ? 'Setting…' : 'Use for applications'}
          </button>
        </div>
      </div>

      {view.variant && <TailorNotes variant={view.variant} onDelete={removeVersion} />}
      {!view.variant && view.role_access && (
        <TailorCard roles={view.roles ?? []} options={view.role_options ?? []} access={view.role_access}
          prepare={() => save(true)} onCreated={(v) => navigate(`/portal/resume-builder/roles/${v.variant!.id}`)} />
      )}

      {view.snapshot_due && (
        <div className="rounded-lg border border-primary-200 bg-primary-50 px-4 py-3 text-sm text-primary-900 flex flex-wrap items-center justify-between gap-2">
          <span>You’re in semester {view.semester}. Save this semester’s version so you can see how your resume grows.</span>
          <button onClick={snapshot} disabled={!!busy} className={ghostBtn}><Camera className="w-4 h-4" aria-hidden="true" />Save semester {view.semester} version</button>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-start">
        <div className="space-y-4">
          <Card title="Name line and contact">
            <label className="block">
              <span className="block text-xs font-medium text-gray-500 mb-1">Headline</span>
              <input value={content.headline} maxLength={120} className={inputClass} placeholder="e.g. Computer Science undergraduate · Backend & cloud"
                onChange={(e) => set({ headline: e.target.value })} />
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              {CONTACT_FIELDS.map((f) => (
                <label key={f.key} className="block">
                  <span className="block text-xs font-medium text-gray-500 mb-1">{f.label}</span>
                  <input value={content.contact[f.key]} maxLength={f.key === 'phone' ? 30 : 300} placeholder={f.placeholder} className={inputClass}
                    onChange={(e) => set({ contact: { ...content.contact, [f.key]: e.target.value } })} />
                </label>
              ))}
            </div>
          </Card>

          <Card title="Summary">
            <textarea rows={4} value={content.summary} maxLength={1200} className={inputClass}
              placeholder="Two or three lines: what you study, what you’re good at, and the kind of role you want."
              onChange={(e) => set({ summary: e.target.value })} />
          </Card>

          <Card title="Education">
            {content.education.map((e, i) => (
              <div key={i} className="grid gap-2 sm:grid-cols-2 rounded-lg border border-gray-200 p-3">
                {(['institution', 'degree', 'field', 'score', 'start', 'end'] as (keyof Education)[]).map((k) => (
                  <input key={k} aria-label={`Education ${i + 1} ${k}`} value={e[k]} className={inputClass}
                    maxLength={k === 'institution' ? 200 : k === 'start' || k === 'end' ? 20 : 120}
                    placeholder={{ institution: 'College or school', degree: 'Degree, e.g. B.E.', field: 'Branch, e.g. Computer Science', score: 'CGPA 8.4 / 92%', start: 'From (year)', end: 'To (year)', details: '' }[k]}
                    onChange={(ev) => set({ education: content.education.map((x, j) => (j === i ? { ...x, [k]: ev.target.value } : x)) })} />
                ))}
                <input aria-label={`Education ${i + 1} details`} value={e.details} maxLength={300} className={cn(inputClass, 'sm:col-span-2')}
                  placeholder="Optional: relevant coursework, honours"
                  onChange={(ev) => set({ education: content.education.map((x, j) => (j === i ? { ...x, details: ev.target.value } : x)) })} />
                <button type="button" onClick={() => set({ education: content.education.filter((_, j) => j !== i) })}
                  className="text-xs text-red-600 hover:underline justify-self-start">Remove</button>
              </div>
            ))}
            {content.education.length < 6 && (
              <button type="button" onClick={() => set({ education: [...content.education, { ...EMPTY_EDU }] })} className={ghostBtn}>
                <Plus className="w-4 h-4" aria-hidden="true" />Add education (e.g. Class XII)
              </button>
            )}
          </Card>

          <Card title="Skills">
            {content.skills.map((g, i) => (
              <div key={i} className="grid gap-2 sm:grid-cols-[10rem_1fr_auto] items-start">
                <input aria-label={`Skill group ${i + 1} name`} value={g.group} maxLength={60} className={inputClass} placeholder="Group, e.g. Languages"
                  onChange={(e) => set({ skills: content.skills.map((x, j) => (j === i ? { ...x, group: e.target.value } : x)) })} />
                <CommaInput label={`Skill group ${i + 1} items`} items={g.items}
                  onChange={(items) => set({ skills: content.skills.map((x, j) => (j === i ? { ...x, items } : x)) })} />
                <button type="button" aria-label={`Remove skill group ${i + 1}`} onClick={() => set({ skills: content.skills.filter((_, j) => j !== i) })} className={ghostBtn}>
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>
            ))}
            {content.skills.length < 8 && (
              <button type="button" onClick={() => set({ skills: [...content.skills, { group: '', items: [] }] })} className={ghostBtn}>
                <Plus className="w-4 h-4" aria-hidden="true" />Add a skill group
              </button>
            )}
          </Card>

          <Card title="Projects, internships and more">
            {view.achievements.length === 0 ? (
              <p className="text-sm text-gray-500">
                Nothing yet. <Link to="/portal/achievements" className="text-primary-600 hover:underline">Add a project, internship or certificate</Link> and it appears on your resume.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {view.achievements.map((a) => {
                  const included = !content.hidden.includes(a.id)
                  return (
                    <li key={a.id}>
                      <label className="flex items-start gap-2 text-sm cursor-pointer">
                        <input type="checkbox" className="mt-1" checked={included}
                          onChange={() => set({ hidden: included ? [...content.hidden, a.id] : content.hidden.filter((h) => h !== a.id) })} />
                        <span className={cn(!included && 'text-gray-400 line-through')}>
                          {a.title}{a.organisation && ` — ${a.organisation}`}
                          <span className="ml-1.5 text-xs text-gray-500 no-underline">{SECTION_LABEL[a.kind] ?? a.kind}{a.dates && ` · ${a.dates}`}</span>
                        </span>
                      </label>
                      {included && (
                        <Wording id={a.id} original={a.description} value={content.descriptions?.[String(a.id)] ?? ''}
                          onChange={(text) => {
                            const next = { ...(content.descriptions ?? {}) }
                            if (text.trim()) next[String(a.id)] = text
                            else delete next[String(a.id)]
                            set({ descriptions: next })
                          }} />
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
            <Link to="/portal/achievements" className="inline-flex items-center gap-1.5 text-sm text-primary-600 hover:underline">
              <Trophy className="w-4 h-4" aria-hidden="true" />Add or edit on Achievements
            </Link>
          </Card>

          <Card title="Your own sections">
            <p className="text-xs text-gray-500">Positions of responsibility, languages, volunteering: anything else. One point per line.</p>
            {content.extra.map((x, i) => (
              <div key={i} className="space-y-2 rounded-lg border border-gray-200 p-3">
                <div className="flex gap-2">
                  <input aria-label={`Section ${i + 1} title`} value={x.title} maxLength={60} className={inputClass} placeholder="Section title, e.g. Positions of Responsibility"
                    onChange={(e) => set({ extra: content.extra.map((y, j) => (j === i ? { ...y, title: e.target.value } : y)) })} />
                  <button type="button" aria-label={`Remove section ${i + 1}`} onClick={() => set({ extra: content.extra.filter((_, j) => j !== i) })} className={ghostBtn}>
                    <X className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
                <textarea aria-label={`Section ${i + 1} points`} rows={3} value={x.items.join('\n')} className={inputClass}
                  placeholder={'Class representative, 2025–26\nOrganised the department tech fest'}
                  onChange={(e) => set({ extra: content.extra.map((y, j) => (j === i ? { ...y, items: e.target.value.split('\n').slice(0, 12) } : y)) })} />
              </div>
            ))}
            {content.extra.length < 6 && (
              <button type="button" onClick={() => set({ extra: [...content.extra, { title: '', items: [] }] })} className={ghostBtn}>
                <Plus className="w-4 h-4" aria-hidden="true" />Add a section
              </button>
            )}
          </Card>

          <Card title="Section order">
            <ol className="space-y-1">
              {content.section_order.map((key, i) => (
                <li key={key} className="flex items-center justify-between gap-2 text-sm rounded-md px-2 py-1 hover:bg-gray-50">
                  <span>{SECTION_LABEL[key]}</span>
                  <span className="flex gap-1">
                    <button type="button" aria-label={`Move ${SECTION_LABEL[key]} up`} disabled={i === 0} className="p-1 rounded hover:bg-gray-100 disabled:opacity-30"
                      onClick={() => set({ section_order: swap(content.section_order, i, i - 1) })}><ArrowUp className="w-3.5 h-3.5" /></button>
                    <button type="button" aria-label={`Move ${SECTION_LABEL[key]} down`} disabled={i === content.section_order.length - 1} className="p-1 rounded hover:bg-gray-100 disabled:opacity-30"
                      onClick={() => set({ section_order: swap(content.section_order, i, i + 1) })}><ArrowDown className="w-3.5 h-3.5" /></button>
                  </span>
                </li>
              ))}
            </ol>
          </Card>

          {!view.variant && <Card title="Saved versions">
            <p className="text-xs text-gray-500">A copy of your resume as it stood, so you can see how it grew. Saving one doesn’t change your resume.</p>
            {view.snapshots.length > 0 && (
              <ul className="divide-y divide-gray-100">
                {view.snapshots.map((s) => (
                  <li key={s.id} className="py-2 flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span><span className="font-medium text-gray-900">{s.label}</span>
                      <span className="text-xs text-gray-500"> · {formatDate(s.created_at)} · {s.items} {s.items === 1 ? 'item' : 'items'}</span></span>
                    <span className="flex gap-1">
                      <button type="button" className={ghostBtn} onClick={() => downloadPdf(`/portal/me/resume-builder/snapshots/${s.id}/pdf`, 'Resume.pdf').catch((e) => toast.error(apiError(e, 'Could not make the PDF.')))}>
                        <Download className="w-4 h-4" aria-hidden="true" /><span className="sr-only">Download {s.label}</span>
                      </button>
                      <button type="button" className={ghostBtn} onClick={() => removeSnapshot(s)}>
                        <Trash2 className="w-4 h-4 text-red-600" aria-hidden="true" /><span className="sr-only">Delete {s.label}</span>
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <button onClick={snapshot} disabled={!!busy} className={ghostBtn}>
              <Camera className="w-4 h-4" aria-hidden="true" />{busy === 'snap' ? 'Saving…' : `Save ${view.semester ? `semester ${view.semester}` : 'this'} version`}
            </button>
          </Card>}
        </div>

        <div className="lg:sticky lg:top-4 space-y-2">
          <p className="text-xs text-gray-500 flex items-center gap-1.5">
            Preview{dirty && <span className="text-amber-700">· not saved yet</span>}
            {view.resume_url && <span className="ml-auto inline-flex items-center gap-1 text-green-700"><CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />A resume is set for applications</span>}
          </p>
          <Preview content={content} pool={view.pool} originals={view.achievements} name={name} />
        </div>
      </div>
    </div>
  )
}

function swap<T>(list: T[], a: number, b: number): T[] {
  const next = [...list]
  ;[next[a], next[b]] = [next[b], next[a]]
  return next
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
      <h2 className="font-semibold text-gray-900 text-sm">{title}</h2>
      {children}
    </section>
  )
}

/** Comma-separated text that keeps what the student is typing until they leave the field. */
function CommaInput({ label, items, onChange }: { label: string; items: string[]; onChange: (items: string[]) => void }) {
  const [text, setText] = useState(items.join(', '))
  useEffect(() => { setText(items.join(', ')) }, [items.join('|')]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <input aria-label={label} value={text} className={inputClass} placeholder="Python, Java, SQL"
      onChange={(e) => setText(e.target.value)}
      onBlur={() => onChange(text.split(',').map((s) => s.trim()).filter(Boolean).slice(0, 40))} />
  )
}

/** Mirrors the PDF's layout closely enough to edit against. */
function Preview({ content, pool, originals, name }: { content: Content; pool: Item[]; originals: EditorRow[]; name: string }) {
  const c = content.contact
  const contact = [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio].filter(Boolean).join(' | ')
  const own = new Map(originals.map((a) => [a.id, a.description]))
  const rank = new Map((content.achievement_order ?? []).map((id, i) => [id, i]))
  const items = (kind: SectionKey) => pool
    .filter((i) => i.kind === kind && !content.hidden.includes(i.id))
    .map((i) => ({ ...i, description: content.descriptions?.[String(i.id)]?.trim() || own.get(i.id) || null }))
    .sort((a, b) => (rank.get(a.id) ?? rank.size) - (rank.get(b.id) ?? rank.size))
  const Heading = ({ children }: { children: React.ReactNode }) => (
    <h3 className="mt-3 mb-1 text-[11px] font-bold tracking-wide text-gray-900 uppercase border-b border-gray-400 pb-0.5">{children}</h3>
  )
  return (
    <article aria-label="Resume preview" className="bg-white border border-gray-300 shadow-sm rounded-sm p-6 text-[12px] leading-snug text-gray-900 font-[Helvetica,Arial,sans-serif] min-h-[600px]">
      <p className="text-center text-xl font-bold">{name}</p>
      {content.headline && <p className="text-center text-gray-600">{content.headline}</p>}
      {contact && <p className="text-center text-[11px] text-gray-600 mt-0.5 break-words">{contact}</p>}
      {content.section_order.map((key) => {
        if (key === 'summary') return content.summary ? <div key={key}><Heading>Summary</Heading><p className="whitespace-pre-line">{content.summary}</p></div> : null
        if (key === 'education') {
          const rows = content.education.filter((e) => e.institution || e.degree)
          return rows.length ? (
            <div key={key}><Heading>Education</Heading>
              {rows.map((e, i) => (
                <div key={i} className="mb-1.5">
                  <p><b>{e.institution || [e.degree, e.field].filter(Boolean).join(', ')}</b>
                    {(e.start || e.end) && <span className="text-gray-600"> · {[e.start, e.end].filter(Boolean).join(' – ')}</span>}</p>
                  <p>{[e.institution ? [e.degree, e.field].filter(Boolean).join(', ') : '', e.score].filter(Boolean).join(' · ')}</p>
                  {e.details && <p className="text-[11px] text-gray-600">{e.details}</p>}
                </div>
              ))}
            </div>
          ) : null
        }
        if (key === 'skills') {
          const groups = content.skills.filter((g) => g.items.length)
          return groups.length ? <div key={key}><Heading>Skills</Heading>{groups.map((g, i) => <p key={i}><b>{g.group || 'Skills'}:</b> {g.items.join(', ')}</p>)}</div> : null
        }
        if (key === 'extra') {
          return content.extra.filter((x) => x.title && x.items.some((i) => i.trim())).map((x, i) => (
            <div key={`extra-${i}`}><Heading>{x.title}</Heading>
              <ul className="list-disc pl-4">{x.items.filter((p) => p.trim()).map((p, j) => <li key={j}>{p}</li>)}</ul>
            </div>
          ))
        }
        const list = items(key)
        return list.length ? (
          <div key={key}><Heading>{SECTION_LABEL[key]}</Heading>
            {list.map((i) => (
              <div key={i.id} className="mb-1.5">
                <p><b>{i.title}{i.organisation && ` — ${i.organisation}`}</b>{i.dates && <span className="text-gray-600"> · {i.dates}</span>}</p>
                {i.description && <p className="whitespace-pre-line">{i.description}</p>}
                {(i.skills.length > 0 || i.url) && <p className="text-[11px] text-gray-600 break-all">{[i.skills.length ? `Skills: ${i.skills.join(', ')}` : '', i.url ?? ''].filter(Boolean).join(' · ')}</p>}
              </div>
            ))}
          </div>
        ) : null
      })}
    </article>
  )
}


/** Optional wording for one achievement on this resume only. */
function Wording({ id, original, value, onChange }: { id: number; original: string | null; value: string; onChange: (text: string) => void }) {
  const [open, setOpen] = useState(!!value)
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="ml-6 inline-flex items-center gap-1 text-xs text-primary-600 hover:underline">
        <Pencil className="w-3 h-3" aria-hidden="true" />Reword for this resume
      </button>
    )
  }
  return (
    <div className="ml-6 mt-1 space-y-1">
      <textarea aria-label={`Wording for achievement ${id}`} rows={2} maxLength={600} value={value} className={inputClass}
        placeholder={original || 'Describe it for this resume'} onChange={(e) => onChange(e.target.value)} />
      <p className="text-[11px] text-gray-500">Only on this resume; your achievement keeps its own description.{value && <> <button type="button" className="text-primary-600 hover:underline" onClick={() => { onChange(''); setOpen(false) }}>Use the original</button></>}</p>
    </div>
  )
}

/** What the tailoring changed, and what the role asks for that isn't shown yet. */
function TailorNotes({ variant, onDelete }: { variant: Variant; onDelete: () => void }) {
  const { changes, gaps } = variant.notes
  return (
    <section className="grid gap-3 md:grid-cols-2">
      <div className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm text-violet-950">
        <h2 className="font-semibold flex items-center gap-1.5"><Sparkles className="w-4 h-4" aria-hidden="true" />What was tailored</h2>
        {changes.length ? <ul className="mt-2 list-disc pl-5 space-y-0.5">{changes.map((c) => <li key={c}>{c}</li>)}</ul>
          : <p className="mt-2">Your achievements were reordered and re-worded for this role.</p>}
        <p className="mt-2 text-xs text-violet-800">Everything on it comes from your own record. Check the wording reads true before you send it.</p>
      </div>
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
        <h2 className="font-semibold">What this role asks for that you haven’t shown yet</h2>
        {gaps.length ? <ul className="mt-2 list-disc pl-5 space-y-0.5">{gaps.map((g) => <li key={g}>{g}</li>)}</ul>
          : <p className="mt-2">Nothing major. Your record covers what this role usually asks for.</p>}
        <p className="mt-2 text-xs text-amber-800">These are not on your resume. Build them, add them to <Link to="/portal/achievements" className="underline">Achievements</Link>, and they’ll appear.</p>
        <button type="button" onClick={onDelete} className="mt-3 inline-flex items-center gap-1 text-xs text-red-700 hover:underline">
          <Trash2 className="w-3 h-3" aria-hidden="true" />Delete this version
        </button>
      </div>
    </section>
  )
}

/** Premium: make a version of the resume for one role. */
function TailorCard({ roles, options, access, prepare, onCreated }: {
  prepare: () => Promise<boolean>
  roles: RoleSummary[]
  options: { role: string; company: string | null }[]
  access: { plan: 'free' | 'premium' | 'gold'; used: number; limit: number }
  onCreated: (view: View) => void
}) {
  const toast = useToast()
  const [role, setRole] = useState('')
  const [company, setCompany] = useState('')
  const [jd, setJd] = useState('')
  const [showJd, setShowJd] = useState(false)
  const [busy, setBusy] = useState(false)
  const left = Math.max(access.limit - access.used, 0)
  const locked = access.limit === 0

  const tailor = async () => {
    if (role.trim().length < 2) { toast.error('Name the role first.'); return }
    // The tailored copy starts from the saved resume, so save edits first.
    if (!(await prepare())) return
    setBusy(true)
    try {
      const r = await api.post<View>(`${BASE}/roles`, { role: role.trim(), company: company.trim() || null, job_description: jd.trim() || null })
      toast.success('Your tailored resume is ready')
      onCreated(r.data)
    } catch (e) {
      toast.error(apiError(e, 'Could not tailor your resume.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold text-gray-900 flex items-center gap-1.5"><Sparkles className="w-4 h-4 text-violet-600" aria-hidden="true" />Tailor it for a role</h2>
          <p className="text-xs text-gray-500 mt-0.5 max-w-xl">
            AI makes a copy of this resume aimed at one role: your most relevant work first, worded for that role, and what you’re missing listed
            separately. It only uses what is already on your record.
          </p>
        </div>
        {!locked && <span className="text-xs text-gray-500">{left} of {access.limit} left this month</span>}
      </div>

      {roles.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {roles.map((r) => (
            <li key={r.id}>
              <Link to={`/portal/resume-builder/roles/${r.id}`} className="inline-flex items-center gap-1 px-3 py-1 rounded-full border border-violet-200 bg-violet-50 text-sm text-violet-900 hover:bg-violet-100">
                {r.role}{r.company && <span className="text-violet-700"> at {r.company}</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}

      {locked ? (
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm text-gray-700 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5"><Lock className="w-4 h-4 text-gray-500" aria-hidden="true" />Role-specific resumes come with Premium (5 a month) and Gold (20 a month).</span>
          <Link to="/portal/subscription" className="text-primary-600 hover:underline font-medium">See plans</Link>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <input aria-label="Role" list="tailor-roles" value={role} maxLength={80} className={inputClass} placeholder="Role, e.g. Backend Developer"
              onChange={(e) => {
                setRole(e.target.value)
                const hit = options.find((o) => o.role === e.target.value)
                if (hit?.company && !company) setCompany(hit.company)
              }} />
            <datalist id="tailor-roles">{options.map((o) => <option key={`${o.role}|${o.company ?? ''}`} value={o.role} />)}</datalist>
            <input aria-label="Company (optional)" value={company} maxLength={120} className={inputClass} placeholder="Company (optional)"
              onChange={(e) => setCompany(e.target.value)} />
          </div>
          {showJd ? (
            <textarea aria-label="Job description (optional)" rows={4} maxLength={4000} value={jd} className={inputClass}
              placeholder="Paste the job description, if you have it. The resume is tailored to it." onChange={(e) => setJd(e.target.value)} />
          ) : (
            <button type="button" onClick={() => setShowJd(true)} className="text-xs text-primary-600 hover:underline">+ Paste a job description</button>
          )}
          <div className="flex items-center gap-3">
            <button type="button" onClick={tailor} disabled={busy || left === 0} className={primaryBtn}>
              <Sparkles className="w-4 h-4" aria-hidden="true" />{busy ? 'Tailoring… (about a minute)' : 'Tailor my resume'}
            </button>
            {left === 0 && <span className="text-xs text-amber-700">You’ve used this month’s. <Link to="/portal/subscription" className="underline">See plans</Link></span>}
          </div>
        </div>
      )}
    </section>
  )
}
