import { useCallback, useEffect, useState } from 'react'
import { Pencil, Radar } from 'lucide-react'
import api from '@/lib/api'
import type { CompanyTechRadar } from '@/types'
import { formatDate } from '@/lib/utils'
import { useToast } from '@/components/ui/toast'
import { TechRadarItems } from '@/components/TechRadarList'
import { inputClass, primaryBtn } from '@/pages/mentoring/mentoring-ui'
import { apiError } from '@/pages/portal/coach-ui'

/** "What they're building": the TechRadar for this company, and the official
 *  sources the weekly scan should read first. */
export default function TechRadarPanel({ companyId, canEdit }: { companyId: number; canEdit: boolean }) {
  const toast = useToast()
  const [data, setData] = useState<CompanyTechRadar | null>(null)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({ tech_stack: '', engineering_blog_url: '', careers_url: '' })

  const load = useCallback(() => {
    api.get<CompanyTechRadar>(`/tech-radar/companies/${companyId}`).then((r) => {
      setData(r.data)
      setForm({ tech_stack: r.data.tech_stack ?? '', engineering_blog_url: r.data.engineering_blog_url ?? '', careers_url: r.data.careers_url ?? '' })
    }).catch(() => setData(null))
  }, [companyId])
  useEffect(load, [load])

  const save = async () => {
    for (const k of ['engineering_blog_url', 'careers_url'] as const) {
      if (form[k].trim() && !/^https?:\/\//i.test(form[k].trim())) { toast.error('Links start with https://'); return }
    }
    try {
      await api.put(`/companies/${companyId}`, {
        tech_stack: form.tech_stack.trim(), engineering_blog_url: form.engineering_blog_url.trim(), careers_url: form.careers_url.trim(),
      })
      toast.success('Saved. The next scan reads these first.')
      setEditing(false)
      load()
    } catch (e) {
      toast.error(apiError(e, 'Could not save.'))
    }
  }

  if (!data) return null
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-gray-800 flex items-center gap-2"><Radar className="w-4 h-4 text-primary-600" />What they’re building</h3>
          <p className="text-xs text-gray-500">
            TechRadar reads {data.company}’s own engineering blog and newsroom.{' '}
            {data.last_read ? `Last read ${formatDate(data.last_read)}.` : data.schedule_enabled ? 'Not read yet; it’s in the weekly queue.' : 'The weekly scan is switched off.'}
            {' '}Students preparing for this company see these too.
          </p>
        </div>
        {canEdit && !editing && (
          <button type="button" onClick={() => setEditing(true)} className="inline-flex items-center gap-1 text-sm text-primary-600 hover:underline">
            <Pencil className="w-3.5 h-3.5" />Official sources
          </button>
        )}
      </div>

      {editing ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Engineering blog</span>
            <input value={form.engineering_blog_url} onChange={(e) => setForm({ ...form, engineering_blog_url: e.target.value })} maxLength={500} className={inputClass} placeholder="https://" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Careers site</span>
            <input value={form.careers_url} onChange={(e) => setForm({ ...form, careers_url: e.target.value })} maxLength={500} className={inputClass} placeholder="https://" />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-gray-500 mb-1">Known tech stack</span>
            <input value={form.tech_stack} onChange={(e) => setForm({ ...form, tech_stack: e.target.value })} maxLength={500} className={inputClass} placeholder="Java, Kafka, AWS" />
          </label>
          <div className="md:col-span-3 flex gap-2 justify-end">
            <button type="button" onClick={() => setEditing(false)} className="px-3 py-2 rounded-lg text-sm border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
            <button type="button" onClick={save} className={primaryBtn}>Save</button>
          </div>
        </div>
      ) : (data.tech_stack || data.engineering_blog_url) && (
        <p className="text-xs text-gray-600">
          {data.tech_stack && <>Stack: <span className="text-gray-800">{data.tech_stack}</span></>}
          {data.engineering_blog_url && <> · <a href={data.engineering_blog_url} target="_blank" rel="noopener noreferrer" className="text-primary-600 hover:underline">Engineering blog</a></>}
        </p>
      )}

      {data.developments.length > 0
        ? <TechRadarItems items={data.developments} />
        : <p className="text-sm text-gray-500">Nothing yet.</p>}
    </div>
  )
}
