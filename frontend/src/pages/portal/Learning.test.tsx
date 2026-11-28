/**
 * pages/portal/Learning.tsx - the learning library.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import Learning from '@/pages/portal/Learning'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const SQL = { id: 3, slug: 'sqlbolt', title: 'SQLBolt', provider: 'SQLBolt', url: 'https://sqlbolt.com/', kind: 'practice', level: 'beginner',
  about: 'Interactive SQL lessons.', skills: ['SQL'], hours: 3, cost: 'free', state: null }

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('Learning', () => {
  it('picks resources for missing skills and saves progress', async () => {
    const sent: unknown[] = []
    server.use(
      http.get('*/api/portal/learning', () => HttpResponse.json({
        recommended: [{ skill: 'SQL / databases', role: 'Software Developer', resources: [SQL] }],
        has_targets: true, items: [SQL], total: 1, skills: [{ name: 'SQL', count: 1 }], mine: { saved: 0, started: 0, done: 0 },
      })),
      http.put('*/api/portal/learning/3/state', async ({ request }) => { sent.push(await request.json()); return HttpResponse.json({ id: 3, state: 'started' }) }),
    )
    renderWithProviders(<Learning />)
    expect(await screen.findByText('Picked for the skills you’re missing')).toBeInTheDocument()
    expect(screen.getByText('for Software Developer')).toBeInTheDocument()
    const [first] = screen.getAllByRole('button', { name: 'Doing it' })
    await userEvent.click(first)
    expect(sent).toEqual([{ state: 'started' }])
    expect(await screen.findByText(/Only mine \(1 doing/)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Doing it' })[1]).toHaveAttribute('aria-pressed', 'true')
  })
})
