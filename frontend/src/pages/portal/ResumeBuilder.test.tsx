/**
 * pages/portal/ResumeBuilder.tsx - the resume builder.
 *
 * The preview must follow the editor without a round trip: unticking an
 * achievement takes it off, and the change is marked unsaved until saved.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import ResumeBuilder from '@/pages/portal/ResumeBuilder'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent, within } from '../../test/utils'

const CONTENT = {
  headline: '', summary: 'Backend-minded CSE student.',
  contact: { email: 'a@example.com', phone: '', location: '', linkedin: '', github: '', portfolio: '' },
  education: [{ institution: 'RIT', degree: 'B.E.', field: 'CSE', start: '', end: '2027', score: 'CGPA 8.4', details: '' }],
  skills: [{ group: 'Languages', items: ['Python', 'SQL'] }], extra: [], hidden: [], descriptions: {}, achievement_order: [],
  section_order: ['summary', 'education', 'skills', 'internship', 'project', 'competition', 'certification', 'publication', 'extra'],
}
const VIEW = {
  content: CONTENT,
  pool: [{ id: 9, kind: 'project', title: 'Chat app', organisation: null, dates: 'Jan 2026', description: null, skills: [], url: null }],
  achievements: [{ id: 9, kind: 'project', title: 'Chat app', organisation: null, dates: 'Jan 2026', status: 'unreviewed', included: true, description: 'A chat app' }],
  roles: [], role_options: [{ role: 'Backend Developer', company: null }], role_access: { plan: 'free', used: 0, limit: 0 },
  snapshots: [], semester: 3, snapshot_due: true, resume_url: null,
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student', full_name: 'Asha Rao' }))
  server.use(http.get('*/api/portal/me/resume-builder', () => HttpResponse.json(VIEW)))
})

describe('ResumeBuilder', () => {
  it('previews the profile and achievements, and follows a tick', async () => {
    renderWithProviders(<ResumeBuilder />)
    const preview = await screen.findByRole('article', { name: 'Resume preview' })
    expect(within(preview).getByText('Asha Rao')).toBeInTheDocument()
    expect(within(preview).getByText('Chat app')).toBeInTheDocument()
    expect(within(preview).getByText(/Python, SQL/)).toBeInTheDocument()
    expect(screen.getByText(/semester 3/i, { selector: 'span' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('checkbox', { name: /Chat app/ }))
    expect(within(preview).queryByText('Chat app')).not.toBeInTheDocument()
    expect(screen.getByText(/not saved yet/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('rewording an achievement shows in the preview, and Free sees the upgrade', async () => {
    renderWithProviders(<ResumeBuilder />)
    const preview = await screen.findByRole('article', { name: 'Resume preview' })
    expect(within(preview).getByText('A chat app')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Reword for this resume/ }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Wording for achievement 9' }), 'Real-time chat in FastAPI')
    expect(within(preview).getByText('Real-time chat in FastAPI')).toBeInTheDocument()
    expect(screen.getByText(/come with Premium/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Tailor my resume/ })).not.toBeInTheDocument()
  })

  it('a role version shows what was tailored and what is missing', async () => {
    server.use(http.get('*/api/portal/me/resume-builder/roles/4', () => HttpResponse.json({
      ...VIEW, snapshots: [], snapshot_due: false, roles: undefined, role_access: undefined,
      variant: { id: 4, role: 'Backend Developer', company: 'Zoho', created_at: '2026-11-22T10:00:00', job_description: null,
        notes: { changes: ['Led with backend projects'], gaps: ['System design'] } },
    })))
    renderWithProviders(<ResumeBuilder roleId={4} />)
    expect(await screen.findByRole('heading', { name: /Backend Developer/ })).toBeInTheDocument()
    expect(screen.getByText('Led with backend projects')).toBeInTheDocument()
    expect(screen.getByText('System design')).toBeInTheDocument()
    expect(screen.queryByText('Saved versions')).not.toBeInTheDocument()
  })
})
