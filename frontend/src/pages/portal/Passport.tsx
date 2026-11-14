import { useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { SquareUser, Copy, RefreshCw, Link2Off, Share2, Eye, Download } from 'lucide-react'
import api from '@/lib/api'
import type { MyPassport, PassportSettings } from '@/types'
import { useToast } from '@/components/ui/toast'
import { useConfirm } from '@/components/ui/confirm-context'
import { apiError, ErrorNote } from './coach-ui'
import PassportView from './PassportView'

const TOGGLES: { key: keyof PassportSettings; label: string; hint: string }[] = [
  { key: 'show_cgpa', label: 'Show my CGPA', hint: 'From the college record' },
  { key: 'show_links', label: 'Show LinkedIn & GitHub', hint: 'If you have added them' },
  { key: 'show_resume', label: 'Include my resume PDF', hint: 'Anyone with the link can download it' },
]

export default function Passport() {
  const toast = useToast()
  const confirm = useConfirm()
  const [data, setData] = useState<MyPassport | null>(null)
  const [qr, setQr] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const url = data?.token ? `${window.location.origin}/p/${data.token}` : ''

  useEffect(() => {
    api.get<MyPassport>('/portal/me/passport').then((r) => setData(r.data)).catch((e) => setError(apiError(e, 'Could not load your passport.')))
  }, [])

  useEffect(() => {
    if (!url) { setQr(''); return }
    QRCode.toDataURL(url, { margin: 1, width: 240 }).then(setQr).catch(() => setQr(''))
  }, [url])

  const call = async (fn: () => Promise<{ data: MyPassport }>, ok?: string) => {
    setBusy(true)
    try {
      const { data } = await fn()
      setData(data)
      if (ok) toast.success(ok)
    } catch (err) {
      toast.error(apiError(err, 'Something went wrong. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  const share = () => call(() => api.post('/portal/me/passport'), 'Your passport link is live')
  const rotate = async () => {
    if (!(await confirm({
      title: 'Get a new link?',
      message: 'The current link stops working for everyone you have sent it to.',
      confirmLabel: 'Replace link',
      tone: 'warning',
    }))) return
    call(() => api.post('/portal/me/passport'), 'New link created. The old one no longer works.')
  }
  const stop = async () => {
    if (!(await confirm({
      title: 'Stop sharing?',
      message: 'The link stops working immediately. You can share again later with a new link.',
      confirmLabel: 'Stop sharing',
      tone: 'warning',
    }))) return
    call(() => api.delete('/portal/me/passport'), 'Sharing turned off')
  }
  const toggle = (key: keyof PassportSettings, value: boolean) =>
    data && call(() => api.put('/portal/me/passport/settings', { ...data.settings, [key]: value }))

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url)
      toast.success('Link copied')
    } catch {
      toast.info(url)
    }
  }

  if (error) return <ErrorNote text={error} />
  if (!data) return <div className="text-center py-20 text-gray-400">Loading...</div>

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <SquareUser className="w-6 h-6 text-primary-600" /> Placement Passport
        </h1>
        <p className="text-sm text-gray-500">
          One link for recruiters. Every item shows how it's backed, so verified training stands out from what you've only listed.
        </p>
        <p className="text-xs text-gray-500 mt-1">
          Separately, recruiters your college invites can see your college profile (CGPA, skills, projects, training and resume)
          for their drives you're eligible for, and may shortlist you. They never see your phone, email or roll number.
        </p>
      </div>

      <section className="bg-white rounded-xl border border-gray-200 p-4">
        {!data.enabled ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-gray-600">Your passport is private. Share it to get a link and QR code.</p>
            <button onClick={share} disabled={busy}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium disabled:opacity-60">
              <Share2 className="w-4 h-4" /> Share my passport
            </button>
          </div>
        ) : (
          <div className="flex flex-col sm:flex-row gap-5">
            {qr && (
              <div className="shrink-0 text-center">
                <img src={qr} alt="QR code for your passport link" className="w-36 h-36 rounded-lg border border-gray-200" />
                <a href={qr} download="placement-passport-qr.png" className="inline-flex items-center gap-1 mt-1 text-xs text-primary-600 hover:underline">
                  <Download className="w-3.5 h-3.5" /> Download QR
                </a>
              </div>
            )}
            <div className="flex-1 min-w-0 space-y-3">
              <div className="flex gap-2">
                <input readOnly value={url} onFocus={(e) => e.currentTarget.select()}
                  className="flex-1 min-w-0 px-3 py-2 border border-gray-300 rounded-lg text-sm bg-gray-50 text-gray-700" />
                <button onClick={copy} className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium">
                  <Copy className="w-4 h-4" /> Copy
                </button>
              </div>
              <p className="flex items-center gap-1.5 text-xs text-gray-500"><Eye className="w-3.5 h-3.5" />Opened {data.views} time{data.views === 1 ? '' : 's'}</p>
              <div className="flex flex-wrap gap-2">
                <button onClick={rotate} disabled={busy} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700">
                  <RefreshCw className="w-4 h-4" /> New link
                </button>
                <button onClick={stop} disabled={busy} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700">
                  <Link2Off className="w-4 h-4" /> Stop sharing
                </button>
              </div>
            </div>
          </div>
        )}
        <div className="mt-4 pt-4 border-t border-gray-100 grid grid-cols-1 sm:grid-cols-3 gap-3">
          {TOGGLES.map((t) => (
            <label key={t.key} className="flex items-start gap-2 text-sm text-gray-700 cursor-pointer">
              <input type="checkbox" className="mt-0.5 rounded" checked={data.settings[t.key]} disabled={busy}
                onChange={(e) => toggle(t.key, e.target.checked)} />
              <span>{t.label}<span className="block text-[11px] text-gray-400">{t.hint}</span></span>
            </label>
          ))}
        </div>
      </section>

      <div>
        <h2 className="text-sm font-semibold text-gray-700 mb-2">What recruiters see</h2>
        <PassportView data={data.preview} />
      </div>
    </div>
  )
}
