import { useEffect, useRef, useState } from 'react'
import { Mic, Send, Square, Sparkles, Flag, RotateCcw, Users } from 'lucide-react'
import api from '@/lib/api'
import type { GDEvaluation, GDLine } from '@/types'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { apiError } from './coach-ui'
import { speechSupported, useSpeech } from './useSpeech'

interface Peer { name: string; style: string }

const PEER_STYLE: Record<string, string> = {
  Aditi: 'bg-violet-100 text-violet-700',
  Rahul: 'bg-orange-100 text-orange-700',
  Sneha: 'bg-teal-100 text-teal-700',
}

const SCORE_LABELS: Record<keyof GDEvaluation['scores'], string> = {
  initiation: 'Initiation',
  content: 'Content',
  building_on_others: 'Building on others',
  clarity: 'Clarity',
  confidence: 'Confidence',
  leadership: 'Leadership',
}

/**
 * Practice group discussion against three simulated peers with different
 * temperaments. The transcript lives here, in the browser: the server is
 * stateless and checks the transcript on every turn, so nothing half-finished
 * is stored and an abandoned GD costs nothing further.
 */
export default function GroupDiscussion() {
  const firstName = useAuthStore((s) => s.user?.full_name?.split(' ')[0]) || 'You'
  const [topics, setTopics] = useState<string[]>([])
  const [peers, setPeers] = useState<Peer[]>([])
  const [maxTurns, setMaxTurns] = useState(10)
  const [topic, setTopic] = useState('')
  const [custom, setCustom] = useState('')
  const [started, setStarted] = useState(false)
  const [lines, setLines] = useState<GDLine[]>([])
  const [draft, setDraft] = useState('')
  const [waiting, setWaiting] = useState(false)
  const [evaluating, setEvaluating] = useState(false)
  const [result, setResult] = useState<GDEvaluation | null>(null)
  const [error, setError] = useState('')
  const speech = useSpeech()
  const bottom = useRef<HTMLDivElement>(null)

  useEffect(() => {
    api.get('/portal/me/practice/gd/topics').then((r) => {
      setTopics(r.data.topics)
      setPeers(r.data.peers)
      setMaxTurns(r.data.max_turns)
      setTopic(r.data.topics[Math.floor(Math.random() * r.data.topics.length)])
    }).catch(() => setError('Could not load GD topics.'))
  }, [])

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [lines, waiting])

  const myTurns = lines.filter((l) => l.speaker === 'you').length
  const theTopic = custom.trim() || topic

  const peersSpeak = async (transcript: GDLine[]) => {
    setWaiting(true)
    setError('')
    try {
      const { data } = await api.post('/portal/me/practice/gd/turn', { topic: theTopic, transcript })
      setLines([...transcript, ...data.messages])
    } catch (err) {
      setError(apiError(err, 'The others went quiet. Try sending again.'))
    } finally {
      setWaiting(false)
    }
  }

  const begin = (iOpen: boolean) => {
    setStarted(true)
    setLines([])
    setResult(null)
    if (!iOpen) peersSpeak([])
  }

  const say = () => {
    const text = (speech.listening ? speech.stop().text : draft).trim()
    if (!text) return
    const next = [...lines, { speaker: 'you', text }]
    setLines(next)
    setDraft('')
    speech.reset()
    if (next.filter((l) => l.speaker === 'you').length < maxTurns) peersSpeak(next)
  }

  const finish = async () => {
    setEvaluating(true)
    setError('')
    try {
      const { data } = await api.post<GDEvaluation>('/portal/me/practice/gd/evaluate', { topic: theTopic, transcript: lines })
      setResult(data)
    } catch (err) {
      setError(apiError(err, 'Could not evaluate the discussion.'))
    } finally {
      setEvaluating(false)
    }
  }

  const reset = () => {
    setStarted(false)
    setLines([])
    setResult(null)
    setError('')
    speech.reset()
  }

  if (!started) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <div>
          <h2 className="font-semibold text-gray-900 flex items-center gap-2"><Users className="w-5 h-5 text-primary-600" />Practise a group discussion</h2>
          <p className="text-sm text-gray-500">Three AI participants with different styles. Make your points, respond to theirs, and end when you're ready for feedback.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {peers.map((p) => (
            <span key={p.name} className={cn('px-2.5 py-1 rounded-full text-xs', PEER_STYLE[p.name])} title={p.style}>
              <span className="font-semibold">{p.name}</span> · {p.style.split(';')[0]}
            </span>
          ))}
        </div>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Topic</span>
          <select value={topic} onChange={(e) => { setTopic(e.target.value); setCustom('') }}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500">
            {topics.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-gray-500 mb-1">Or your own topic</span>
          <input value={custom} onChange={(e) => setCustom(e.target.value)} maxLength={300} placeholder="e.g. Should engineering colleges drop attendance requirements?"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500" />
        </label>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => begin(true)} disabled={!theTopic} className="flex items-center gap-1.5 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50">
            <Flag className="w-4 h-4" />I'll open the discussion
          </button>
          <button onClick={() => begin(false)} disabled={!theTopic} className="flex items-center gap-1.5 border border-gray-200 hover:bg-gray-50 text-gray-700 text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50">
            Let someone else start
          </button>
        </div>
        <p className="text-[11px] text-gray-400">Opening well earns credit for initiation. You can make up to {maxTurns} points.</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-gray-500">Topic</p>
          <p className="font-semibold text-gray-900">{theTopic}</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-500">{myTurns}/{maxTurns} points made</span>
          {!result && (
            <button onClick={finish} disabled={myTurns < 2 || waiting || evaluating}
              title={myTurns < 2 ? 'Make at least two points first' : undefined}
              className="flex items-center gap-1.5 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-3 py-1.5 rounded-lg disabled:opacity-50">
              <Sparkles className="w-4 h-4" />{evaluating ? 'Evaluating...' : 'End & get feedback'}
            </button>
          )}
          <button onClick={reset} className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-600"><RotateCcw className="w-4 h-4" />New GD</button>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-3 max-h-[480px] overflow-y-auto" aria-live="polite">
        {lines.length === 0 && !waiting && <p className="text-sm text-gray-400 text-center py-6">The floor is yours. Open with a clear position and one reason.</p>}
        {lines.map((l, i) => {
          const mine = l.speaker === 'you'
          return (
            <div key={i} className={cn('flex gap-2', mine && 'flex-row-reverse')}>
              <span className={cn('w-8 h-8 rounded-full flex items-center justify-center text-xs font-semibold shrink-0',
                mine ? 'bg-primary-600 text-white' : PEER_STYLE[l.speaker] ?? 'bg-gray-100 text-gray-600')}>
                {(mine ? firstName : l.speaker)[0]}
              </span>
              <div className={cn('max-w-[80%] rounded-2xl px-3 py-2 text-sm', mine ? 'bg-primary-50 text-gray-800 rounded-tr-sm' : 'bg-gray-50 text-gray-800 rounded-tl-sm')}>
                <p className="text-[11px] font-semibold text-gray-500 mb-0.5">{mine ? firstName : l.speaker}</p>
                {l.text}
              </div>
            </div>
          )
        })}
        {waiting && <p className="text-xs text-gray-400 flex items-center gap-1.5"><Sparkles className="w-3.5 h-3.5 animate-pulse" />Someone's about to speak...</p>}
        <div ref={bottom} />
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      {!result && myTurns < maxTurns && (
        <div className="bg-white rounded-xl border border-gray-200 p-3 space-y-2">
          {speech.listening ? (
            <div className="rounded-lg border border-rose-200 bg-rose-50/50 px-3 py-2 text-sm text-gray-700 min-h-[48px]">
              {speech.transcript} <span className="text-gray-400">{speech.interim}</span>
            </div>
          ) : (
            <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={2} maxLength={1200} disabled={waiting}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); say() } }}
              placeholder={myTurns === 0 ? 'Open the discussion: your position and one strong reason...' : 'Respond to a point, add evidence, or move the group forward...'}
              aria-label="Your point" className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-60" />
          )}
          <div className="flex items-center gap-2">
            {speechSupported() && (
              speech.listening
                ? <button onClick={() => { setDraft(speech.stop().text) }} className="flex items-center gap-1.5 border border-rose-200 text-rose-700 text-sm px-3 py-1.5 rounded-lg"><Square className="w-4 h-4" />Stop</button>
                : <button onClick={() => speech.start()} disabled={waiting} className="flex items-center gap-1.5 border border-gray-200 hover:bg-gray-50 text-gray-700 text-sm px-3 py-1.5 rounded-lg disabled:opacity-50"><Mic className="w-4 h-4" />Speak</button>
            )}
            <button onClick={say} disabled={waiting || (!draft.trim() && !speech.transcript)} className="ml-auto flex items-center gap-1.5 bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium px-4 py-1.5 rounded-lg disabled:opacity-50">
              <Send className="w-4 h-4" />Say it
            </button>
          </div>
          {speech.error && <p className="text-xs text-red-600">{speech.error}</p>}
        </div>
      )}

      {result && (
        <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-gray-900">Your GD performance</span>
            <span className={cn('text-xl font-bold', result.overall >= 75 ? 'text-green-600' : result.overall >= 55 ? 'text-amber-600' : 'text-orange-600')}>{result.overall}/100</span>
          </div>
          {result.summary && <p className="text-sm text-gray-600">{result.summary}</p>}
          <div className="space-y-2">
            {(Object.keys(SCORE_LABELS) as (keyof GDEvaluation['scores'])[]).map((k) => (
              <div key={k}>
                <div className="flex justify-between text-xs mb-0.5"><span className="text-gray-600">{SCORE_LABELS[k]}</span><span className="font-medium text-gray-900">{result.scores[k]}/10</span></div>
                <div className="h-1.5 rounded-full bg-gray-100 overflow-hidden"><div className="h-full rounded-full bg-primary-500" style={{ width: `${result.scores[k] * 10}%` }} /></div>
              </div>
            ))}
          </div>
          {result.strengths.length > 0 && <div><p className="text-xs font-semibold text-green-700 mb-0.5">What worked</p><ul className="list-disc pl-4 text-sm text-gray-700 space-y-0.5">{result.strengths.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          {result.improvements.length > 0 && <div><p className="text-xs font-semibold text-amber-700 mb-0.5">Next time</p><ul className="list-disc pl-4 text-sm text-gray-700 space-y-0.5">{result.improvements.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          {result.better_line && <p className="text-sm text-gray-700 bg-primary-50 rounded-lg px-3 py-2"><span className="font-medium">Try saying:</span> {result.better_line}</p>}
          <p className="text-[11px] text-gray-400">Saved to your readiness: GDs count toward communication.</p>
        </div>
      )}
    </div>
  )
}
