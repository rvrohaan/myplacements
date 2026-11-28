/**
 * Runs a student's code against a problem's tests, in a Web Worker in their
 * own browser: never on our server. JavaScript gets a fresh worker per run;
 * Python runs on Pyodide (CPython compiled to WebAssembly), loaded once from
 * the jsDelivr CDN and kept for later runs. A run that doesn't finish in time
 * has its worker killed, which is what stops an infinite loop.
 *
 * Results are compared as JSON, so `[1, 2]` from Python and from JavaScript
 * both match the expected `[1, 2]`, but `1` doesn't match `true`.
 */

export type Language = 'python' | 'javascript'
export interface TestCase { args: unknown[]; expected: unknown }
export interface TestResult { ok: boolean; got?: string; error?: string }
export interface RunResult { results: TestResult[]; output: string; error?: string; timedOut?: boolean }

const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/'
const RUN_MS = 8000
const LOAD_MS = 60000

const JS_WORKER = `
self.onmessage = (e) => {
  const { code, fn, tests } = e.data
  const out = []
  const show = (x) => (typeof x === 'string' ? x : (() => { try { return JSON.stringify(x) } catch { return String(x) } })())
  const log = (...a) => { if (out.length < 200) out.push(a.map(show).join(' ')) }
  const sandboxConsole = { log, error: log, warn: log, info: log }
  let f
  try {
    f = new Function('console', code + '\\n;return typeof ' + fn + ' === "function" ? ' + fn + ' : undefined;')(sandboxConsole)
  } catch (err) {
    self.postMessage({ error: String(err), results: [], output: out.join('\\n') })
    return
  }
  if (typeof f !== 'function') {
    self.postMessage({ error: 'Define a function called ' + fn + '.', results: [], output: out.join('\\n') })
    return
  }
  const results = tests.map((t) => {
    try {
      const got = f(...JSON.parse(JSON.stringify(t.args)))
      const g = got === undefined ? undefined : JSON.stringify(got)
      return { ok: g === JSON.stringify(t.expected), got: g === undefined ? 'undefined' : g }
    } catch (err) {
      return { ok: false, error: String(err) }
    }
  })
  self.postMessage({ results, output: out.join('\\n') })
}
`

const PY_HARNESS = `
import json, sys, io, traceback

def __judge():
    buf, old = io.StringIO(), sys.stdout
    sys.stdout = buf
    try:
        ns = {}
        try:
            exec(__code, ns)
        except Exception as e:
            return {"error": "".join(traceback.format_exception_only(type(e), e)).strip(), "results": []}
        f = ns.get(__fn)
        if not callable(f):
            return {"error": "Define a function called " + __fn + ".", "results": []}
        out = []
        for t in json.loads(__tests):
            try:
                got = f(*t["args"])
                try:
                    g = json.dumps(got, sort_keys=True)
                except (TypeError, ValueError):
                    out.append({"ok": False, "got": repr(got)[:300]})
                    continue
                out.append({"ok": g == json.dumps(t["expected"], sort_keys=True), "got": g[:300]})
            except Exception as e:
                out.append({"ok": False, "error": "".join(traceback.format_exception_only(type(e), e)).strip()[:500]})
        return {"results": out}
    finally:
        sys.stdout = old
        __printed.append(buf.getvalue()[-4000:])

__printed = []
__r = __judge()
__r["output"] = __printed[0] if __printed else ""
json.dumps(__r)
`

const PY_WORKER = `
importScripts('${PYODIDE}pyodide.js')
const ready = loadPyodide({ indexURL: '${PYODIDE}' }).then((p) => { self.postMessage({ type: 'ready' }); return p })
  .catch((err) => { self.postMessage({ type: 'load-error', error: String(err) }); throw err })
self.onmessage = async (e) => {
  const py = await ready
  const { code, fn, tests, harness } = e.data
  py.globals.set('__code', code)
  py.globals.set('__fn', fn)
  py.globals.set('__tests', JSON.stringify(tests))
  try {
    self.postMessage({ type: 'result', result: JSON.parse(await py.runPythonAsync(harness)) })
  } catch (err) {
    self.postMessage({ type: 'result', result: { error: String(err), results: [], output: '' } })
  }
}
`

const workerFrom = (source: string) => new Worker(URL.createObjectURL(new Blob([source], { type: 'text/javascript' })))

function runJs(code: string, fn: string, tests: TestCase[]): Promise<RunResult> {
  return new Promise((resolve) => {
    const w = workerFrom(JS_WORKER)
    const timer = setTimeout(() => {
      w.terminate()
      resolve({ results: [], output: '', timedOut: true, error: `Stopped after ${RUN_MS / 1000} seconds. Is there a loop that never ends?` })
    }, RUN_MS)
    w.onmessage = (e) => { clearTimeout(timer); w.terminate(); resolve(e.data as RunResult) }
    w.onerror = (e) => { clearTimeout(timer); w.terminate(); resolve({ results: [], output: '', error: e.message }) }
    w.postMessage({ code, fn, tests })
  })
}

let py: { worker: Worker; ready: Promise<void> } | null = null

function pythonWorker(): { worker: Worker; ready: Promise<void> } {
  if (py) return py
  const worker = workerFrom(PY_WORKER)
  const ready = new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Python took too long to load. Check your connection and try again.')), LOAD_MS)
    const onMsg = (e: MessageEvent) => {
      if (e.data?.type === 'ready') { clearTimeout(timer); worker.removeEventListener('message', onMsg); resolve() }
      if (e.data?.type === 'load-error') { clearTimeout(timer); worker.removeEventListener('message', onMsg); reject(new Error('Python could not be loaded. Check your connection and try again.')) }
    }
    worker.addEventListener('message', onMsg)
  })
  py = { worker, ready }
  ready.catch(() => { worker.terminate(); py = null })
  return py
}

/** Starts loading Python ahead of the first run, so "Run" feels quick. */
export function warmUp(language: Language) {
  if (language === 'python') pythonWorker().ready.catch(() => undefined)
}

async function runPython(code: string, fn: string, tests: TestCase[]): Promise<RunResult> {
  const p = pythonWorker()
  try {
    await p.ready
  } catch (err) {
    return { results: [], output: '', error: (err as Error).message }
  }
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      p.worker.terminate()
      py = null   // the next run loads a fresh Python
      resolve({ results: [], output: '', timedOut: true, error: `Stopped after ${RUN_MS / 1000} seconds. Is there a loop that never ends?` })
    }, RUN_MS)
    const onMsg = (e: MessageEvent) => {
      if (e.data?.type !== 'result') return
      clearTimeout(timer)
      p.worker.removeEventListener('message', onMsg)
      resolve(e.data.result as RunResult)
    }
    p.worker.addEventListener('message', onMsg)
    p.worker.postMessage({ code, fn, tests, harness: PY_HARNESS })
  })
}

export function runCode(language: Language, code: string, fn: string, tests: TestCase[]): Promise<RunResult> {
  return language === 'python' ? runPython(code, fn, tests) : runJs(code, fn, tests)
}
