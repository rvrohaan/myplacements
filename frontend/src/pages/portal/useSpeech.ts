import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Speech-to-text through the browser's own Web Speech API.
 *
 * Chrome and Edge support it (they send the audio to their vendor's speech
 * service to transcribe it); Firefox and some others do not, and the UI falls
 * back to typing. MyPlacements never receives or stores audio - only the
 * transcript, and only when the student submits it.
 *
 * Indian English (en-IN) is requested because it recognises Indian accents and
 * names noticeably better than en-US.
 */

// The Web Speech API is not in TypeScript's DOM lib, so describe the slice we use.
interface RecognitionResultItem { transcript: string }
interface RecognitionResult { isFinal: boolean; 0: RecognitionResultItem }
interface RecognitionEvent { resultIndex: number; results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  start: () => void
  stop: () => void
  onresult: ((e: RecognitionEvent) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
}
type RecognitionCtor = new () => Recognition

function ctor(): RecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function speechSupported(): boolean {
  return typeof window !== 'undefined' && ctor() !== null
}

export function useSpeech() {
  const [listening, setListening] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [interim, setInterim] = useState('')
  const [error, setError] = useState('')
  const [seconds, setSeconds] = useState(0)
  const rec = useRef<Recognition | null>(null)
  const finalText = useRef('')
  const startedAt = useRef<number | null>(null)
  const wanted = useRef(false)
  const timer = useRef<number | null>(null)

  const stopTimer = () => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = null
  }

  const start = useCallback(() => {
    const C = ctor()
    if (!C) {
      setError('Voice answers need Chrome or Edge. You can type your answer instead.')
      return
    }
    setError('')
    finalText.current = ''
    setTranscript('')
    setInterim('')
    setSeconds(0)
    const r = new C()
    r.lang = 'en-IN'
    r.continuous = true
    r.interimResults = true
    r.onresult = (e) => {
      let live = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        if (res.isFinal) finalText.current += `${res[0].transcript.trim()} `
        else live += res[0].transcript
      }
      setTranscript(finalText.current.trim())
      setInterim(live)
    }
    r.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        setError('Microphone access was blocked. Allow it in your browser to answer by voice.')
        wanted.current = false
      } else if (e.error !== 'no-speech' && e.error !== 'aborted') {
        setError('Speech recognition stopped unexpectedly. Try again or type your answer.')
      }
    }
    // Recognition ends by itself after a silence; restart it until the student
    // presses stop, so a thinking pause doesn't cut the answer short.
    r.onend = () => {
      if (wanted.current) {
        try { r.start() } catch { /* already restarting */ }
        return
      }
      setListening(false)
      setInterim('')
      stopTimer()
    }
    rec.current = r
    wanted.current = true
    startedAt.current = Date.now()
    timer.current = window.setInterval(() => {
      if (startedAt.current) setSeconds(Math.round((Date.now() - startedAt.current) / 1000))
    }, 500)
    try {
      r.start()
      setListening(true)
    } catch {
      setError('Could not start the microphone.')
      wanted.current = false
      stopTimer()
    }
  }, [])

  /** Stop listening. Returns the final transcript and how long the answer took. */
  const stop = useCallback((): { text: string; seconds: number } => {
    wanted.current = false
    rec.current?.stop()
    stopTimer()
    const secs = startedAt.current ? (Date.now() - startedAt.current) / 1000 : 0
    setSeconds(Math.round(secs))
    setListening(false)
    return { text: finalText.current.trim(), seconds: secs }
  }, [])

  const reset = useCallback(() => {
    finalText.current = ''
    startedAt.current = null
    setTranscript('')
    setInterim('')
    setSeconds(0)
    setError('')
  }, [])

  useEffect(() => () => {
    wanted.current = false
    rec.current?.stop()
    stopTimer()
  }, [])

  return { listening, transcript, interim, error, seconds, start, stop, reset, setTranscript }
}
