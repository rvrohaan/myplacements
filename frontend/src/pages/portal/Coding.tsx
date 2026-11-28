import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Circle, Code2, Info, Play, RotateCcw, XCircle } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { runCode, warmUp, type Language, type RunResult, type TestCase } from '@/lib/codeRunner'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { ghostBtn, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError, ErrorNote } from './coach-ui'

/**
 * Coding practice: write one function, run it against the tests. The code
 * runs in the student's own browser, so this is practice: it isn't a verified
 * score and doesn't go on the passport.
 */

interface ListItem { slug: string; title: string; difficulty: 'easy' | 'medium' | 'hard'; topics: string[]; solved: boolean; tried: boolean }
interface Saved { code: string; passed: number; total: number; solved: boolean; updated_at: string }
interface Problem {
  slug: string; title: string; difficulty: ListItem['difficulty']; topics: string[]; statement: string; notes: string | null
  function: string; params: { name: string; type: string; about: string }[]; tests: TestCase[]; examples: number
  starter: Record<Language, string>; saved: Partial<Record<Language, Saved>>
}

const DIFFICULTY: Record<ListItem['difficulty'], string> = {
  easy: 'bg-green-50 text-green-700 border-green-200', medium: 'bg-amber-50 text-amber-700 border-amber-200', hard: 'bg-red-50 text-red-700 border-red-200',
}
const LANG_LABEL: Record<Language, string> = { python: 'Python', javascript: 'JavaScript' }
const PRACTICE_NOTE = 'Your code runs in your own browser, so results here are practice: they aren’t a verified score and don’t go on your passport.'

function Difficulty({ d }: { d: ListItem['difficulty'] }) {
  return <span className={cn('text-[11px] px-1.5 py-0.5 rounded border capitalize', DIFFICULTY[d])}>{d}</span>
}

export default function Coding() {
  const [data, setData] = useState<{ problems: ListItem[]; solved: number; total: number } | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get('/portal/coding').then((r) => setData(r.data)).catch((e) => setError(apiError(e, 'Could not load the problems.')))
  }, [])
  if (error) return <ErrorNote text={error} />
  if (!data) return <p className="text-sm text-gray-400">Loading…</p>
  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Coding Practice</h1>
        <p className="text-sm text-gray-500 mt-1 max-w-2xl">
          Problems like the ones in campus coding rounds. Write the function in Python or JavaScript and run it against the tests.
        </p>
        <p className="text-xs text-gray-500 mt-2 flex gap-1.5"><Info className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />{PRACTICE_NOTE}</p>
      </div>
      <p className="text-sm text-gray-700">You’ve solved {data.solved} of {data.total}.</p>
      <ul className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
        {data.problems.map((p) => (
          <li key={p.slug}>
            <Link to={`/portal/coding/${p.slug}`} className="flex flex-wrap items-center gap-3 px-4 py-3 hover:bg-gray-50">
              {p.solved
                ? <CheckCircle2 className="w-4 h-4 text-green-600" aria-label="Solved" />
                : <Circle className={cn('w-4 h-4', p.tried ? 'text-amber-500' : 'text-gray-300')} aria-label={p.tried ? 'Tried' : 'Not tried'} />}
              <span className="font-medium text-gray-900 flex-1 min-w-[10rem]">{p.title}</span>
              <span className="text-xs text-gray-500">{p.topics.join(' · ')}</span>
              <Difficulty d={p.difficulty} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

const show = (v: unknown) => JSON.stringify(v)

export function CodingProblem() {
  const { slug } = useParams()
  const toast = useToast()
  const confirm = useConfirm()
  const [p, setP] = useState<Problem | null>(null)
  const [error, setError] = useState('')
  const [language, setLanguage] = useState<Language>('python')
  const [code, setCode] = useState('')
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<RunResult | null>(null)
  const editor = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    api.get<Problem>(`/portal/coding/${slug}`)
      .then((r) => {
        setP(r.data)
        const lang: Language = r.data.saved.python || !r.data.saved.javascript ? 'python' : 'javascript'
        setLanguage(lang)
        setCode(r.data.saved[lang]?.code ?? r.data.starter[lang])
      })
      .catch((e) => setError(apiError(e, 'Could not load the problem.')))
  }, [slug])
  useEffect(() => { warmUp(language) }, [language])

  if (error) return <ErrorNote text={error} />
  if (!p) return <p className="text-sm text-gray-400">Loading…</p>

  const switchTo = (lang: Language) => {
    setLanguage(lang)
    setCode(p.saved[lang]?.code ?? p.starter[lang])
    setResult(null)
  }
  const reset = async () => {
    if (!(await confirm({ title: 'Start again?', message: 'Your code in the editor is replaced with the empty function.', confirmLabel: 'Start again', tone: 'danger' }))) return
    setCode(p.starter[language])
    setResult(null)
  }
  const run = async () => {
    setRunning(true)
    setResult(null)
    const r = await runCode(language, code, p.function, p.tests)
    setResult(r)
    setRunning(false)
    const passed = r.results.filter((x) => x.ok).length
    const total = r.results.length ? p.tests.length : 0
    try {
      const saved = await api.put<Problem>(`/portal/coding/${p.slug}/attempt`, { language, code, passed, total })
      setP({ ...p, saved: saved.data.saved })
      if (total && passed === total) toast.success('Every test passed')
    } catch (e) {
      toast.error(apiError(e, 'Your code ran, but it could not be saved.'))
    }
  }
  const onKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== 'Tab' || e.shiftKey) return
    e.preventDefault()
    const el = e.currentTarget
    const indent = language === 'python' ? '    ' : '  '
    const { selectionStart: a, selectionEnd: b } = el
    const next = code.slice(0, a) + indent + code.slice(b)
    setCode(next)
    requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = a + indent.length })
  }

  const passed = result ? result.results.filter((x) => x.ok).length : 0
  return (
    <div className="space-y-4 max-w-6xl">
      <Link to="/portal/coding" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800">
        <ArrowLeft className="w-4 h-4" aria-hidden="true" />All problems
      </Link>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-gray-900">{p.title}</h1>
            <Difficulty d={p.difficulty} />
            {Object.values(p.saved).some((s) => s?.solved) && <span className="text-xs text-green-700 inline-flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />Solved</span>}
          </div>
          <p className="text-sm text-gray-800 whitespace-pre-line">{p.statement}</p>
          <div>
            <h2 className="text-sm font-semibold text-gray-900">Write</h2>
            <p className="text-sm font-mono text-gray-800 mt-1">{p.function}({p.params.map((x) => x.name).join(', ')})</p>
            <ul className="text-xs text-gray-600 mt-1 space-y-0.5">
              {p.params.map((x) => <li key={x.name}><code className="font-mono">{x.name}</code>: {x.about}</li>)}
            </ul>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-gray-900">Examples</h2>
            <ul className="mt-1 space-y-1">
              {p.tests.slice(0, p.examples).map((t, i) => (
                <li key={i} className="text-xs font-mono bg-gray-50 rounded px-2 py-1 text-gray-800 break-all">
                  {p.function}({t.args.map(show).join(', ')}) → {show(t.expected)}
                </li>
              ))}
            </ul>
          </div>
          {p.notes && <p className="text-xs text-gray-600"><span className="font-medium">Think about:</span> {p.notes}</p>}
          <p className="text-[11px] text-gray-400">{PRACTICE_NOTE}</p>
        </section>

        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex gap-1" role="tablist" aria-label="Language">
              {(['python', 'javascript'] as const).map((l) => (
                <button key={l} role="tab" aria-selected={language === l} onClick={() => switchTo(l)}
                  className={cn('px-3 py-1.5 rounded-lg text-sm border', language === l ? 'bg-gray-900 text-white border-gray-900' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
                  {LANG_LABEL[l]}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <button onClick={reset} className={ghostBtn}><RotateCcw className="w-4 h-4" aria-hidden="true" />Start again</button>
              <button onClick={run} disabled={running} className={primaryBtn}>
                <Play className="w-4 h-4" aria-hidden="true" />{running ? (language === 'python' ? 'Running (Python loads the first time)…' : 'Running…') : 'Run tests'}
              </button>
            </div>
          </div>
          <textarea ref={editor} aria-label={`${LANG_LABEL[language]} code`} value={code} onChange={(e) => setCode(e.target.value)} onKeyDown={onKey}
            spellCheck={false} autoCapitalize="off" autoCorrect="off" rows={16}
            className="w-full rounded-xl border border-gray-300 bg-gray-950 text-gray-100 font-mono text-sm p-3 leading-relaxed focus:outline-none focus:ring-2 focus:ring-primary-500" />

          {result && (
            <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2" aria-live="polite">
              {result.error
                ? <p className="text-sm text-red-700 font-mono whitespace-pre-wrap">{result.error}</p>
                : <p className={cn('text-sm font-medium', passed === p.tests.length ? 'text-green-700' : 'text-gray-900')}>{passed} of {p.tests.length} tests passed</p>}
              {result.results.length > 0 && (
                <ul className="space-y-1">
                  {result.results.map((r, i) => (
                    <li key={i} className="text-xs font-mono flex gap-1.5 items-start">
                      {r.ok ? <CheckCircle2 className="w-3.5 h-3.5 text-green-600 shrink-0 mt-0.5" aria-label="Passed" /> : <XCircle className="w-3.5 h-3.5 text-red-600 shrink-0 mt-0.5" aria-label="Failed" />}
                      <span className="break-all text-gray-700">
                        {p.function}({p.tests[i].args.map(show).join(', ')})
                        {!r.ok && <> → expected {show(p.tests[i].expected)}, {r.error ? <span className="text-red-700">{r.error}</span> : <>got {r.got}</>}</>}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {result.output && (
                <details>
                  <summary className="text-xs text-gray-500 cursor-pointer">What your code printed</summary>
                  <pre className="text-xs bg-gray-50 rounded p-2 mt-1 whitespace-pre-wrap">{result.output}</pre>
                </details>
              )}
            </div>
          )}
          {!result && !running && (
            <p className="text-xs text-gray-500 flex items-center gap-1.5"><Code2 className="w-3.5 h-3.5" aria-hidden="true" />Run the tests to check your function. Your code is saved each time you run it.</p>
          )}
        </section>
      </div>
    </div>
  )
}
