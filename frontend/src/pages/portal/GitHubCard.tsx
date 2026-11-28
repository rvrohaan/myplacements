import { useEffect, useState } from 'react'
import { BadgeCheck, Check, Copy, FolderGit2, Plus, RefreshCw, Star, Unlink } from 'lucide-react'
import api from '@/lib/api'
import { formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { ghostBtn, inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from './coach-ui'

/**
 * The student's public GitHub on the Achievements page: link a username, prove
 * it's theirs with a code in their bio, and turn repositories into projects.
 * Only public data is read; we never ask for a GitHub password or token.
 */

interface Repo {
  id: number; name: string; description: string | null; url: string; homepage: string | null
  language: string | null; topics: string[]; stars: number; forks: number; fork: boolean; archived: boolean
  pushed_at: string | null; project_id: number | null
}
export type GitHubData =
  | { linked: false }
  | {
    linked: true; username: string; name: string | null; avatar_url: string | null; profile_url: string
    public_repos: number | null; followers: number | null; verified: boolean; verify_code: string | null
    synced_at: string | null; last_error: string | null
    languages: { language: string; repos: number }[]; repos: Repo[]
  }

const SHOWN = 6

export default function GitHubCard({ onProjectAdded }: { onProjectAdded: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<GitHubData | null>(null)
  const [username, setUsername] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const [showForks, setShowForks] = useState(false)

  useEffect(() => {
    api.get<GitHubData>('/portal/me/github').then((r) => setData(r.data)).catch(() => setData({ linked: false }))
  }, [])

  const run = async (key: string, call: () => Promise<{ data: GitHubData }>, failure: string, ok?: string) => {
    setBusy(key)
    try {
      const r = await call()
      setData(r.data)
      if (ok) toast.success(ok)
      return true
    } catch (e) {
      toast.error(apiError(e, failure))
      return false
    } finally {
      setBusy(null)
    }
  }

  if (!data) return null

  if (!data.linked) {
    return (
      <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-2" aria-label="GitHub">
        <h2 className="font-semibold text-gray-900 flex items-center gap-2"><FolderGit2 className="w-4 h-4" aria-hidden="true" />Bring in your GitHub projects</h2>
        <p className="text-sm text-gray-500">
          Link your GitHub username and we’ll list your public repositories, so you can add the good ones here as projects.
          We only read what’s public; we never ask for your GitHub password.
        </p>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => {
          e.preventDefault()
          if (username.trim()) run('link', () => api.post<GitHubData>('/portal/me/github', { username: username.trim() }), 'Could not link that account.', 'GitHub linked')
        }}>
          <input aria-label="GitHub username" value={username} onChange={(e) => setUsername(e.target.value)}
            className={`${inputClass} max-w-xs`} placeholder="Username or github.com/… link" />
          <button type="submit" disabled={busy === 'link' || !username.trim()} className={primaryBtn}>
            {busy === 'link' ? 'Linking…' : 'Link GitHub'}
          </button>
        </form>
      </section>
    )
  }

  const own = data.repos.filter((r) => showForks || !r.fork)
  const forks = data.repos.filter((r) => r.fork).length
  const list = showAll ? own : own.slice(0, SHOWN)

  const unlink = async () => {
    if (!(await confirm({
      title: 'Unlink GitHub?', message: 'Your repositories go from this page. Projects you already added stay on your Achievements.',
      confirmLabel: 'Unlink', tone: 'danger',
    }))) return
    run('unlink', () => api.delete<GitHubData>('/portal/me/github'), 'Could not unlink it.')
  }
  const addProject = async (r: Repo) => {
    if (await run(`repo-${r.id}`, () => api.post<GitHubData>(`/portal/me/github/repos/${r.id}/project`),
      'Could not add it.', `${r.name} added to your projects`)) onProjectAdded()
  }

  return (
    <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3" aria-label="GitHub">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          {data.avatar_url && <img src={data.avatar_url} alt="" className="w-9 h-9 rounded-full" />}
          <div className="min-w-0">
            <a href={data.profile_url} target="_blank" rel="noreferrer" className="font-semibold text-gray-900 hover:underline">
              github.com/{data.username}
            </a>
            <p className="text-xs text-gray-500 flex flex-wrap items-center gap-x-2">
              {data.verified
                ? <span className="inline-flex items-center gap-1 text-green-700"><BadgeCheck className="w-3.5 h-3.5" aria-hidden="true" />Confirmed as yours</span>
                : <span>Not confirmed as yours yet</span>}
              {data.synced_at && <span>Read {formatDate(data.synced_at)}</span>}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => run('sync', () => api.post<GitHubData>('/portal/me/github/sync'), 'Could not sync.', 'Synced')}
            disabled={!!busy} className={ghostBtn}>
            <RefreshCw className="w-4 h-4" aria-hidden="true" />{busy === 'sync' ? 'Syncing…' : 'Sync'}
          </button>
          <button onClick={unlink} disabled={!!busy} className={ghostBtn}><Unlink className="w-4 h-4" aria-hidden="true" />Unlink</button>
        </div>
      </div>

      {!data.verified && data.verify_code && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 space-y-2">
          <p>
            To show it’s your account, add <code className="font-mono font-semibold">{data.verify_code}</code> anywhere in your GitHub bio
            (github.com → your profile → Edit profile), then check. You can remove it straight after.
          </p>
          <div className="flex flex-wrap gap-2">
            <button className={ghostBtn} onClick={() => { navigator.clipboard?.writeText(data.verify_code ?? ''); toast.success('Copied') }}>
              <Copy className="w-4 h-4" aria-hidden="true" />Copy code
            </button>
            <button className={primaryBtn} disabled={!!busy}
              onClick={() => run('verify', () => api.post<GitHubData>('/portal/me/github/verify'), 'Not found in your bio yet.', 'Confirmed: this GitHub is yours')}>
              {busy === 'verify' ? 'Checking…' : 'Check my bio'}
            </button>
          </div>
        </div>
      )}
      {data.last_error && <p className="text-xs text-red-600">{data.last_error}</p>}

      {data.languages.length > 0 && (
        <p className="flex flex-wrap gap-1.5 text-xs" aria-label="Languages">
          {data.languages.map((l) => (
            <span key={l.language} className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">{l.language} · {l.repos}</span>
          ))}
        </p>
      )}

      {own.length === 0 ? (
        <p className="text-sm text-gray-500">No public repositories of your own yet.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {list.map((r) => (
            <li key={r.id} className="py-2 flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <a href={r.url} target="_blank" rel="noreferrer" className="text-sm font-medium text-gray-900 hover:underline">{r.name}</a>
                {r.fork && <span className="ml-1.5 text-[11px] text-gray-400">fork</span>}
                {r.archived && <span className="ml-1.5 text-[11px] text-gray-400">archived</span>}
                {r.description && <p className="text-xs text-gray-500 mt-0.5">{r.description}</p>}
                <p className="text-[11px] text-gray-400 mt-0.5 flex flex-wrap gap-x-2">
                  {r.language && <span>{r.language}</span>}
                  {r.stars > 0 && <span className="inline-flex items-center gap-0.5"><Star className="w-3 h-3" aria-hidden="true" />{r.stars}</span>}
                  {r.pushed_at && <span>Updated {formatDate(r.pushed_at)}</span>}
                </p>
              </div>
              {r.project_id
                ? <span className="text-xs text-green-700 inline-flex items-center gap-1"><Check className="w-3.5 h-3.5" aria-hidden="true" />In your projects</span>
                : (
                  <button onClick={() => addProject(r)} disabled={!!busy} className={ghostBtn} aria-label={`Add ${r.name} as a project`}>
                    <Plus className="w-4 h-4" aria-hidden="true" />{busy === `repo-${r.id}` ? 'Adding…' : 'Add as project'}
                  </button>
                )}
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-3 text-xs">
        {own.length > SHOWN && (
          <button className="text-primary-700 hover:underline" onClick={() => setShowAll(!showAll)}>
            {showAll ? 'Show fewer' : `Show all ${own.length}`}
          </button>
        )}
        {forks > 0 && (
          <button className="text-gray-500 hover:underline" onClick={() => setShowForks(!showForks)}>
            {showForks ? 'Hide forks' : `Show ${forks} ${forks === 1 ? 'fork' : 'forks'}`}
          </button>
        )}
      </div>
    </section>
  )
}
