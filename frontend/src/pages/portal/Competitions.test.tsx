/**
 * pages/portal/Competitions.tsx - competitions open to students.
 *
 * Every card must link to the official page, show how soon it closes, and
 * once the student says they took part, hand them to Achievements with the
 * competition filled in.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import Competitions from '@/pages/portal/Competitions'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const HACK = {
  id: 5, title: 'Smart Build Hackathon', organiser: 'Acme', kind: 'hackathon', mode: 'online', location: null,
  eligibility: 'Any year, teams of 2-4', disciplines: ['any'], skills: ['Python', 'React'], summary: 'Build something useful.',
  prizes: '₹1 lakh', team_size: '2-4', fee: 'Free', registration_url: 'https://unstop.example/smart-build',
  registration_deadline: '2026-11-24', starts_on: null, ends_on: null, fits_discipline: true, your_skills: ['Python'],
  days_left: 2, mark: null,
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('Competitions', () => {
  it('shows the official link, the deadline and the student’s matching skills', async () => {
    server.use(http.get('*/api/portal/competitions', () =>
      HttpResponse.json({ items: [HACK], disciplines: ['engineering'], counts: { saved: 0, registered: 0, done: 0 } })))
    renderWithProviders(<Competitions />)
    expect(await screen.findByRole('heading', { name: 'Smart Build Hackathon' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Official page/ })).toHaveAttribute('href', HACK.registration_url)
    expect(screen.getByText('Closes in 2 days')).toBeInTheDocument()
    expect(screen.getByLabelText('You have this skill')).toBeInTheDocument()
    expect(screen.getByText('Free to enter')).toBeInTheDocument()
  })

  it('marking it taken part offers to add it to Achievements', async () => {
    const sent: unknown[] = []
    server.use(
      http.get('*/api/portal/competitions', () =>
        HttpResponse.json({ items: [HACK], disciplines: ['engineering'], counts: { saved: 0, registered: 0, done: 0 } })),
      http.put('*/api/portal/competitions/5/mark', async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ mark: 'done' })
      }),
    )
    renderWithProviders(<Competitions />)
    await userEvent.click(await screen.findByRole('button', { name: /I took part/ }))
    expect(sent).toEqual([{ status: 'done' }])
    const link = await screen.findByRole('link', { name: 'Add it to Achievements' })
    expect(link.getAttribute('href')).toContain('add=competition')
    expect(link.getAttribute('href')).toContain('title=Smart+Build+Hackathon')
    expect(screen.getByRole('tab', { name: /My list \(1\)/ })).toBeInTheDocument()
  })

  it('says when nothing is open for the student’s discipline', async () => {
    server.use(http.get('*/api/portal/competitions', () =>
      HttpResponse.json({ items: [], disciplines: ['law'], counts: { saved: 0, registered: 0, done: 0 } })))
    renderWithProviders(<Competitions />)
    expect(await screen.findByText(/Nothing open for your discipline/)).toBeInTheDocument()
  })
})
