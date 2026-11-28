/**
 * pages/portal/Exams.tsx - competitive exam pathways.
 *
 * Exams for other disciplines are tucked away until asked for; a cycle is
 * shown only with its official notice; an exam with no official site yet says
 * so rather than linking somewhere unofficial; following moves it to the top.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import Exams from '@/pages/portal/Exams'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent, within } from '../../test/utils'

const base = {
  full_name: null, conducting_body: null, leads_to: null, who_for: null, pattern: null, usual_timing: null,
  resources: [], cycle: null, check_note: 'Dates change every year.', following: false,
}
const ITEMS = [
  { ...base, id: 1, slug: 'gate', name: 'GATE', category: 'postgraduate', disciplines: ['engineering'], official_url: null,
    relevant: true, specific: true, resources: [{ label: 'NPTEL', url: 'https://nptel.ac.in', note: 'Free courses' }] },
  { ...base, id: 2, slug: 'cat', name: 'CAT', category: 'postgraduate', disciplines: ['any'], official_url: 'https://iimcat.ac.in',
    relevant: true, specific: false,
    cycle: { label: 'CAT 2026', dates: '29 November 2026', registration: null, url: 'https://iimcat.ac.in/notice', checked_on: '2026-11-20' } },
  { ...base, id: 3, slug: 'csir-net', name: 'CSIR NET', category: 'research', disciplines: ['science'], official_url: 'https://nta.ac.in',
    relevant: false, specific: false },
]

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
  server.use(http.get('*/api/portal/exams', () => HttpResponse.json({ items: ITEMS, disciplines: ['engineering'] })))
})

describe('Exams', () => {
  it('lists relevant exams, with cycles only from official notices', async () => {
    renderWithProviders(<Exams />)
    expect(await screen.findByRole('heading', { name: 'GATE' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'CSIR NET' })).not.toBeInTheDocument()
    expect(screen.getByText(/official site for this year’s exam is linked here once it is published/)).toBeInTheDocument()
    expect(screen.getByText('Exam: 29 November 2026')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'official notice' })).toHaveAttribute('href', 'https://iimcat.ac.in/notice')
    expect(screen.getByRole('link', { name: 'NPTEL' })).toHaveAttribute('href', 'https://nptel.ac.in')

    await userEvent.click(screen.getByRole('button', { name: /Show 1 more exam/ }))
    expect(screen.getByRole('heading', { name: 'CSIR NET' })).toBeInTheDocument()
  })

  it('following an exam moves it to Preparing for', async () => {
    server.use(http.put('*/api/portal/exams/2/follow', () => HttpResponse.json({ following: true })))
    renderWithProviders(<Exams />)
    const cat = (await screen.findByRole('heading', { name: 'CAT' })).closest('article')!
    await userEvent.click(within(cat).getByRole('button', { name: /I’m preparing for this/ }))
    const section = (await screen.findByRole('heading', { name: 'Preparing for' })).closest('section')!
    expect(within(section).getByRole('heading', { name: 'CAT' })).toBeInTheDocument()
  })
})
