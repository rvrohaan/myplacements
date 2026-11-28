/**
 * pages/portal/ProjectIdeas.tsx - Premium/Gold AI project ideas.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import ProjectIdeas from '@/pages/portal/ProjectIdeas'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const access = (limit: number, used = 0) => ({ industry: { limit, used }, research: { limit: limit ? 3 : 0, used: 0 } })
const IDEA = {
  id: 1, kind: 'research', title: 'Low-cost soil moisture sensing', summary: 'Cheap probes vs lab.', skills_used: ['Python'], skills_new: ['Calibration'],
  difficulty: 'intermediate', weeks: 10, focus: null, status: 'idea', created_at: '2026-11-28T00:00:00',
  details: { research_question: 'Can a capacitive probe match lab readings?', search_terms: ['capacitive soil sensor'] },
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('ProjectIdeas', () => {
  it('shows Free students the plans instead of the generator, and no site link until one is set', async () => {
    server.use(http.get('*/api/portal/projects', () => HttpResponse.json({ ideas: [], access: { plan: 'free', ...access(0) }, ai_available: true, site_url: null })))
    renderWithProviders(<ProjectIdeas />)
    expect(await screen.findByText('Part of Premium and Gold')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Suggest 3 ideas/ })).not.toBeInTheDocument()
    expect(screen.queryByText(/our projects site/)).not.toBeInTheDocument()
  })

  it('generates ideas on Premium and shows research search links', async () => {
    const sent: unknown[] = []
    server.use(
      http.get('*/api/portal/projects', () => HttpResponse.json({ ideas: [], access: { plan: 'premium', ...access(5) }, ai_available: true, site_url: 'https://projects.example.org' })),
      http.post('*/api/portal/projects/generate', async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ new: [1], ideas: [IDEA], access: { plan: 'premium', ...access(5), research: { limit: 3, used: 1 } }, ai_available: true, site_url: 'https://projects.example.org' }, { status: 201 })
      }),
    )
    renderWithProviders(<ProjectIdeas />)
    expect(await screen.findByRole('link', { name: /our projects site/ })).toHaveAttribute('href', 'https://projects.example.org')
    await userEvent.click(screen.getByRole('tab', { name: /Research/ }))
    expect(screen.getByText(/3 of 3 left this month/)).toBeInTheDocument()
    await userEvent.type(screen.getByRole('textbox', { name: 'Focus' }), 'agritech')
    await userEvent.click(screen.getByRole('button', { name: /Suggest 3 ideas/ }))
    expect(sent).toEqual([{ kind: 'research', focus: 'agritech' }])
    expect(await screen.findByText('Low-cost soil moisture sensing')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'capacitive soil sensor' })).toHaveAttribute('href', expect.stringContaining('scholar.google.com'))
    expect(screen.getByText(/2 of 3 left this month/)).toBeInTheDocument()
  })
})
