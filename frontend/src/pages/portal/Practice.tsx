import { useEffect, useState } from 'react'
import { useAuthStore } from '@/store/authStore'
import { useSearchParams } from 'react-router-dom'
import { Sparkles, ChevronDown, MessageSquare, ClipboardList, Check, X, Mic, Keyboard, Square, Users } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import type { DeliveryMetrics, ExamAnswerResult, ExamPaper, InterviewEvaluation, InterviewPrepItem } from '@/types'
import { apiError } from './coach-ui'
import { speechSupported, useSpeech } from './useSpeech'
import GroupDiscussion from './GroupDiscussion'

interface CompanyOption {
  id: number
  name: string
  domain?: string
}

type Mode = 'interview' | 'exam' | 'gd'

const INTERVIEW_TYPES = [
  { value: 'mixed', label: 'Mixed' },
  { value: 'hr', label: 'HR' },
  { value: 'technical', label: 'Technical' },
  { value: 'behavioural', label: 'Behavioural' },
  { value: 'resume', label: 'From my resume' },
  { value: 'case', label: 'Case' },
] as const
type InterviewType = (typeof INTERVIEW_TYPES)[number]['value']

const OPTION_LABELS = ['A', 'B', 'C', 'D', 'E', 'F']

export default function Practice() {
  // A prep kit links here with ?mode=&company=&role= to practise for one drive.
  const [params] = useSearchParams()
  const initialMode = params.get('mode')
  const [mode, setMode] = useState<Mode>(initialMode === 'exam' || initialMode === 'gd' ? initialMode : 'interview')
  const [interviewType, setInterviewType] = useState<InterviewType>('mixed')
  const [companies, setCompanies] = useState<CompanyOption[]>([])
  const [companyId, setCompanyId] = useState(params.get('company') || '')
  const [jobRole, setJobRole] = useState(params.get('role') || '')
  // A student with no college has no company list; they type the company in.
  const independent = !useAuthStore((s) => s.user?.college_id)
  const [companyName, setCompanyName] = useState(params.get('company_name') || '')
  const [items, setItems] = useState<InterviewPrepItem[]>([])
  const [open, setOpen] = useState<number | null>(null)
  // The paper being sat. It arrives without answers: each one is marked by the
  // server when the student commits to an option, and only then revealed.
  const [paper, setPaper] = useState<ExamPaper | null>(null)
  const [sending, setSending] = useState<number | null>(null)
  const [examScore, setExamScore] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/portal/companies').then((r) => setCompanies(r.data)).catch(() => {})
    // Pick up a paper left part-way through, rather than losing it on reload.
    api.get<ExamPaper | null>('/portal/me/practice/exam/current')
      .then((r) => { if (r.data) setPaper(r.data) })
      .catch(() => {})
  }, [])

  const examItems = paper?.questions ?? []
  const hasResults = mode === 'interview' ? items.length > 0 : examItems.length > 0

  const generate = async () => {
    if (mode === 'interview' && !jobRole.trim()) {
      setError('Enter the job role you want to practice for.')
      return
    }
    setLoading(true)
    setError('')
    try {
      if (mode === 'interview') {
        setItems([])
        setOpen(null)
        const { data } = await api.post('/portal/me/practice/interview/questions', {
          job_role: jobRole,
          company_id: companyId ? parseInt(companyId) : null,
          interview_type: interviewType,
        })
        setItems(data.questions)
      } else {
        setPaper(null)
        setExamScore(null)
        // Blank role -> the company's general screening exam (e.g. TCS NQT style).
        const { data } = await api.post<ExamPaper>('/portal/me/practice/exam', {
          job_role: jobRole.trim() || null,
          company_id: !independent && companyId ? parseInt(companyId) : null,
          company_name: independent ? companyName.trim() || null : null,
        })
        setPaper(data)
      }
    } catch (err) {
      setError(apiError(err, 'Could not generate questions. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  const answered = examItems.filter((q) => q.chosen !== undefined).length
  const correct = examItems.filter((q) => q.chosen !== undefined && q.chosen === q.correct_index).length

  const choose = async (position: number, choice: number) => {
    if (!paper || sending !== null) return
    setSending(position)
    setError('')
    try {
      const { data } = await api.post<ExamAnswerResult>(
        `/portal/me/practice/exam/${paper.session_id}/answer`, { position, choice },
      )
      setPaper((p) => p && {
        ...p,
        finished: !!data.result || p.finished,
        questions: p.questions.map((q) => q.position === position
          ? { ...q, chosen: data.chosen, correct_index: data.correct_index, explanation: data.explanation }
          : q),
      })
      if (data.result) setExamScore(data.result.score)
    } catch (err) {
      setError(apiError(err, 'Could not save that answer. Please try again.'))
    } finally {
      setSending(null)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Mock Practice</h1>
        <p className="text-sm text-gray-500">
          Practise interviews (typed or out loud), screening exams and group discussions. Every result feeds your readiness.
        </p>
      </div>

      <div className="flex gap-1 border-b border-gray-200">
        {([
          { value: 'interview', label: 'Mock Interview', icon: MessageSquare },
          { value: 'exam', label: 'Mock Exam', icon: ClipboardList },
          { value: 'gd', label: 'Group Discussion', icon: Users },
        ] as const).map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            onClick={() => { setMode(value); setError('') }}
            disabled={loading}
            className={cn(
              'flex items-center gap-1.5 px-3 py-2.5 text-sm font-medium border-b-2 transition-colors disabled:opacity-60',
              mode === value
                ? 'border-primary-600 text-primary-700'
                : 'border-transparent text-gray-500 hover:text-gray-800'
            )}
          >
            <Icon className="w-4 h-4" />
            {label}
          </button>
        ))}
      </div>

      {mode === 'gd' ? <GroupDiscussion /> : (<>
      <div className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
        {mode === 'interview' && (
          <div className="sm:col-span-2">
            <span className="block text-xs font-medium text-gray-500 mb-1">Interview type</span>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Interview type">
              {INTERVIEW_TYPES.map((t) => (
                <button key={t.value} type="button" onClick={() => setInterviewType(t.value)} disabled={loading}
                  aria-pressed={interviewType === t.value}
                  className={cn('px-3 py-1.5 rounded-full text-sm border transition-colors disabled:opacity-60',
                    interviewType === t.value ? 'bg-primary-600 border-primary-600 text-white' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
                  {t.label}
                </button>
              ))}
            </div>
          </div>
        )}
        <div>
          <label className="block text-xs font-medium text-gray-500 mb-1">
            {mode === 'exam' ? 'Job role (optional)' : 'Job role *'}
          </label>
          <input
            value={jobRole}
            onChange={(e) => setJobRole(e.target.value)}
            disabled={loading}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60"
            placeholder={mode === 'exam' ? 'Leave blank for the general screening exam' : 'e.g. Software Engineer'}
          />
        </div>
        {independent ? (
          <div>
            <label htmlFor="practice-company" className="block text-xs font-medium text-gray-500 mb-1">Target company (optional)</label>
            <input
              id="practice-company"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              disabled={loading}
              maxLength={120}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60"
              placeholder="e.g. TCS, Infosys, Zomato"
            />
          </div>
        ) : (
        <div>
          <label className="block text-xs font-medium text-gray-500 mb-1">Target company (optional)</label>
          <select
            value={companyId}
            onChange={(e) => setCompanyId(e.target.value)}
            disabled={loading}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60"
          >
            <option value="">Any company</option>
            {companies.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>
        )}
        <div className="sm:col-span-2 flex items-center gap-3">
          <button
            onClick={generate}
            disabled={loading}
            className="flex items-center gap-2 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-60 shadow-sm shadow-primary-600/25 transition-colors"
          >
            <Sparkles className="w-4 h-4" />
            {loading
              ? 'Generating...'
              : hasResults
                ? mode === 'interview' ? 'Regenerate' : 'New exam'
                : mode === 'interview' ? 'Generate questions' : 'Start mock exam'}
          </button>
          {mode === 'exam' && !examItems.length && !loading && (
            <p className="text-xs text-gray-400">
              MCQs like the aptitude/screening test rounds held before interviews. Leave the role
              blank for a company's general test (e.g. TCS NQT / Infosys aptitude pattern).
            </p>
          )}
        </div>
      </div>

      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-lg text-red-600 text-sm">{error}</div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-gray-400 py-10 justify-center text-sm">
          <Sparkles className="w-4 h-4 animate-pulse" />
          {mode === 'interview' ? 'Preparing your questions...' : 'Setting your exam paper...'}
        </div>
      ) : mode === 'interview' ? (
        <div className="space-y-2">
          {items.map((item, i) => (
            <div key={i} className="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <button
                onClick={() => setOpen(open === i ? null : i)}
                className="w-full flex items-start justify-between gap-3 px-4 py-3 text-left hover:bg-gray-50"
              >
                <span className="text-sm font-medium text-gray-800">
                  <span className="text-primary-600 mr-1.5">{i + 1}.</span>
                  {item.question}
                </span>
                <ChevronDown className={`w-4 h-4 text-gray-400 shrink-0 mt-0.5 transition-transform ${open === i ? 'rotate-180' : ''}`} />
              </button>
              {open === i && (
                <div className="px-4 pb-4 pt-3 border-t border-gray-100 space-y-4">
                  <AnswerBox question={item.question} jobRole={jobRole} companyId={companyId} />
                  <details>
                    <summary className="text-xs font-semibold text-gray-400 uppercase tracking-wide cursor-pointer hover:text-gray-600">
                      Answer guidance
                    </summary>
                    <p className="mt-1 text-sm text-gray-700 whitespace-pre-line leading-relaxed">{item.answer}</p>
                  </details>
                </div>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {examItems.length > 0 && (
            <div className="flex items-center justify-between bg-white rounded-xl border border-gray-200 px-4 py-3 text-sm">
              <span className="text-gray-500">
                Answered {answered} of {examItems.length}
              </span>
              <span className="flex items-center gap-3">
                {paper?.finished && (
                  <span className="text-xs text-green-600">
                    {examScore !== null ? `Marked: ${examScore}% · ` : ''}Saved to your readiness and passport
                  </span>
                )}
                <span className={cn('font-semibold', answered ? 'text-gray-900' : 'text-gray-400')}>
                  Score: {correct}/{answered || 0}
                </span>
              </span>
            </div>
          )}
          {examItems.map((q, i) => {
            const chosen = q.chosen
            const isAnswered = chosen !== undefined
            return (
              <div key={q.position} className="bg-white rounded-xl border border-gray-200 p-4">
                <div className="flex items-start justify-between gap-2 mb-3">
                  <p className="text-sm font-medium text-gray-800">
                    <span className="text-primary-600 mr-1.5">{i + 1}.</span>
                    {q.question}
                  </p>
                  <span className="shrink-0 px-2 py-0.5 rounded-full bg-gray-100 text-gray-500 text-[11px] font-medium whitespace-nowrap">
                    {q.category}
                  </span>
                </div>
                <div className="space-y-1.5">
                  {q.options.map((opt, j) => {
                    const isCorrect = j === q.correct_index
                    const isChosen = j === chosen
                    return (
                      <button
                        key={j}
                        onClick={() => !isAnswered && choose(q.position, j)}
                        disabled={isAnswered || sending !== null}
                        className={cn(
                          'w-full flex items-start gap-2 text-left text-sm px-3 py-2 rounded-lg border transition-colors',
                          !isAnswered && 'border-gray-200 text-gray-700 hover:border-primary-400 hover:bg-primary-50/50 disabled:opacity-60',
                          isAnswered && isCorrect && 'border-green-300 bg-green-50 text-green-800 font-medium',
                          isAnswered && isChosen && !isCorrect && 'border-red-300 bg-red-50 text-red-700',
                          isAnswered && !isChosen && !isCorrect && 'border-gray-100 text-gray-400'
                        )}
                      >
                        <span className="font-medium shrink-0">{OPTION_LABELS[j]}.</span>
                        <span className="flex-1">{opt}</span>
                        {isAnswered && isCorrect && <Check className="w-4 h-4 shrink-0 mt-0.5" />}
                        {isAnswered && isChosen && !isCorrect && <X className="w-4 h-4 shrink-0 mt-0.5" />}
                      </button>
                    )
                  })}
                </div>
                {isAnswered && q.explanation && (
                  <div className="mt-3 pt-3 border-t border-gray-100">
                    <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1">Explanation</p>
                    <p className="text-sm text-gray-700 leading-relaxed">{q.explanation}</p>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      </>)}
    </div>
  )
}

const DIMENSIONS: { key: keyof InterviewEvaluation['scores']; label: string }[] = [
  { key: 'content', label: 'Content' },
  { key: 'clarity', label: 'Clarity' },
  { key: 'confidence', label: 'Confidence' },
  { key: 'examples', label: 'Examples' },
  { key: 'technical', label: 'Technical' },
]

/** Answer by typing or out loud, and get it marked. Each evaluation is saved
 *  and feeds the communication and interview parts of the readiness score; a
 *  spoken one also carries its measured pace and filler words. */
function AnswerBox({ question, jobRole, companyId }: { question: string; jobRole: string; companyId: string }) {
  const [how, setHow] = useState<'type' | 'speak'>(speechSupported() ? 'speak' : 'type')
  const [answer, setAnswer] = useState('')
  const [duration, setDuration] = useState<number | null>(null)
  const [result, setResult] = useState<InterviewEvaluation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const speech = useSpeech()

  const startSpeaking = () => {
    setResult(null)
    setDuration(null)
    setAnswer('')
    speech.start()
  }
  const stopSpeaking = () => {
    const { text, seconds } = speech.stop()
    setAnswer(text)
    setDuration(seconds)
  }

  const submit = async () => {
    if (answer.trim().length < 20) {
      setError(how === 'speak' ? 'That was very short. Try answering for at least 20-30 seconds.' : 'Write at least a couple of sentences, as you would say them in the interview.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const spoken = how === 'speak' && duration != null
      const { data } = await api.post<InterviewEvaluation>('/portal/me/practice/interview/evaluate', {
        question,
        answer,
        job_role: jobRole.trim() || 'Software Developer',
        company_id: companyId ? parseInt(companyId) : null,
        mode: spoken ? 'voice' : 'typed',
        duration_seconds: spoken ? Math.max(3, Math.round(duration)) : null,
      })
      setResult(data)
    } catch (err) {
      setError(apiError(err, 'Could not evaluate your answer. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Your answer</span>
        <div className="inline-flex rounded-lg border border-gray-200 p-0.5 text-xs" role="group" aria-label="Answer by">
          {(['speak', 'type'] as const).map((h) => (
            <button key={h} type="button" onClick={() => { if (!speech.listening) { setHow(h); setError('') } }}
              aria-pressed={how === h}
              className={cn('flex items-center gap-1 px-2.5 py-1 rounded-md', how === h ? 'bg-primary-600 text-white' : 'text-gray-600')}>
              {h === 'speak' ? <Mic className="w-3.5 h-3.5" /> : <Keyboard className="w-3.5 h-3.5" />}
              {h === 'speak' ? 'Speak' : 'Type'}
            </button>
          ))}
        </div>
      </div>

      {how === 'speak' ? (
        <div className="space-y-2">
          {!speechSupported() ? (
            <p className="text-sm text-amber-700 bg-amber-50 rounded-lg px-3 py-2">Voice answers need Chrome or Edge. Switch to Type to answer here.</p>
          ) : (
            <>
              <div className="flex items-center gap-3">
                {speech.listening ? (
                  <button type="button" onClick={stopSpeaking} className="flex items-center gap-1.5 bg-rose-600 hover:bg-rose-700 text-white text-sm font-medium px-3 py-1.5 rounded-lg">
                    <Square className="w-4 h-4" /> Stop
                  </button>
                ) : (
                  <button type="button" onClick={startSpeaking} disabled={busy} className="flex items-center gap-1.5 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-3 py-1.5 rounded-lg disabled:opacity-50">
                    <Mic className="w-4 h-4" /> {answer ? 'Answer again' : 'Start answering'}
                  </button>
                )}
                {(speech.listening || duration != null) && (
                  <span className={cn('flex items-center gap-1.5 text-sm tabular-nums', speech.listening ? 'text-rose-600' : 'text-gray-500')}>
                    {speech.listening && <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" aria-hidden />}
                    {Math.floor(speech.seconds / 60)}:{String(speech.seconds % 60).padStart(2, '0')}
                  </span>
                )}
              </div>
              {(speech.listening || answer) && (
                <div className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700 min-h-[60px]" aria-live="polite">
                  {speech.listening ? <>{speech.transcript} <span className="text-gray-400">{speech.interim}</span></> : answer}
                </div>
              )}
              <p className="text-[11px] text-gray-400">
                Speak as you would in the room. Your browser transcribes it (Chrome and Edge use their own speech service).
                MyPlacements never receives your audio, only the text.
              </p>
            </>
          )}
          {speech.error && <p className="text-xs text-red-600">{speech.error}</p>}
        </div>
      ) : (
        <textarea
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          rows={4}
          maxLength={4000}
          disabled={busy}
          placeholder="Answer as you would in the interview. You'll get marks and feedback."
          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60"
        />
      )}

      <div className="flex items-center gap-3">
        <button
          onClick={submit}
          disabled={busy || speech.listening || !answer.trim()}
          className="flex items-center gap-1.5 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-3 py-1.5 rounded-lg disabled:opacity-50"
        >
          <Sparkles className="w-4 h-4" />
          {busy ? 'Evaluating...' : result ? 'Evaluate again' : 'Get feedback'}
        </button>
        {error && <span className="text-xs text-red-600">{error}</span>}
      </div>
      {result && (
        <div className="rounded-lg bg-gray-50 p-3 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-800">Overall</span>
            <span className={cn('text-lg font-bold', result.overall >= 75 ? 'text-green-600' : result.overall >= 55 ? 'text-amber-600' : 'text-orange-600')}>
              {result.overall}/100
            </span>
          </div>
          <div className="grid grid-cols-5 gap-2">
            {DIMENSIONS.map((d) => (
              <div key={d.key} className="text-center">
                <p className="text-base font-semibold text-gray-900">{result.scores[d.key]}</p>
                <p className="text-[10px] text-gray-500">{d.label}</p>
              </div>
            ))}
          </div>
          {result.delivery && <DeliveryPanel d={result.delivery} />}
          {result.strengths.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-green-700 mb-0.5">What worked</p>
              <ul className="list-disc pl-4 text-sm text-gray-700 space-y-0.5">{result.strengths.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          )}
          {result.improvements.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-amber-700 mb-0.5">Improve</p>
              <ul className="list-disc pl-4 text-sm text-gray-700 space-y-0.5">{result.improvements.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          )}
          {result.better_answer && (
            <div>
              <p className="text-xs font-semibold text-gray-500 mb-0.5">A stronger answer</p>
              <p className="text-sm text-gray-700 whitespace-pre-line">{result.better_answer}</p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

/** Pace and fillers, as counted by the server from the transcript. */
function DeliveryPanel({ d }: { d: DeliveryMetrics }) {
  const pace = { slow: 'Slow', good: 'Comfortable', fast: 'Fast' }[d.pace]
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-3 space-y-2">
      <p className="text-xs font-semibold text-gray-600 flex items-center gap-1"><Mic className="w-3.5 h-3.5" />Delivery <span className="font-normal text-gray-400">· {d.score}/100</span></p>
      <div className="grid grid-cols-3 gap-2 text-center">
        <div><p className={cn('text-base font-semibold', d.pace === 'good' ? 'text-green-700' : 'text-amber-700')}>{d.wpm}</p><p className="text-[10px] text-gray-500">words/min · {pace}</p></div>
        <div><p className={cn('text-base font-semibold', d.fillers_per_100_words < 3 ? 'text-green-700' : 'text-amber-700')}>{d.filler_count}</p><p className="text-[10px] text-gray-500">filler words</p></div>
        <div><p className="text-base font-semibold text-gray-900">{d.duration_seconds}s</p><p className="text-[10px] text-gray-500">{d.words} words</p></div>
      </div>
      <ul className="text-xs text-gray-600 space-y-0.5">{d.tips.map((t) => <li key={t}>• {t}</li>)}</ul>
      <p className="text-[10px] text-gray-400">Counted from the transcript, which can miss or mishear words, so treat these as approximate.</p>
    </div>
  )
}
