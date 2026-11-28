/**
 * pages/portal/CompanyDirectory.tsx - the national company directory.
 *
 * An empty directory on day one must read as "being put together", not as
 * "no search results"; a filtered search that finds nothing must say so; and
 * picking a sector chip must ask the API for that sector.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import CompanyDirectory from '@/pages/portal/CompanyDirectory'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent, waitFor } from '../../test/utils'

const ZOHO = {
  id: 7, name: 'Zoho', sector: 'Software Products', headquarters: 'Chennai, India', locations: 'Chennai, Tenkasi',
  about: 'Business software.', has_careers_page: true,
}
const ACCESS = { plan: 'free', used: 0, limit: 5, resets_on: '2026-12-01' }

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('CompanyDirectory', () => {
  it('says the directory is being put together when nothing is published', async () => {
    server.use(http.get('*/api/portal/directory', () =>
      HttpResponse.json({ total: 0, offset: 0, items: [], sectors: [], access: ACCESS, opened: [] })))
    renderWithProviders(<CompanyDirectory />)
    expect(await screen.findByText(/being put together/i)).toBeInTheDocument()
  })

  it('lists companies and filters by sector', async () => {
    const asked: (string | null)[] = []
    server.use(http.get('*/api/portal/directory', ({ request }) => {
      const sector = new URL(request.url).searchParams.get('sector')
      asked.push(sector)
      return HttpResponse.json({ total: 1, offset: 0, items: [ZOHO], sectors: [{ sector: 'Software Products', count: 1 }], access: ACCESS, opened: [7] })
    }))
    renderWithProviders(<CompanyDirectory />)
    expect(await screen.findByRole('heading', { name: 'Zoho' })).toBeInTheDocument()
    expect(screen.getByText('Official careers page')).toBeInTheDocument()
    expect(screen.getByText('Opened this month')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Software Products/ }))
    await waitFor(() => expect(asked).toContain('Software Products'))
  })

  it('says when a search finds nothing', async () => {
    server.use(http.get('*/api/portal/directory', ({ request }) => {
      const q = new URL(request.url).searchParams.get('q')
      return HttpResponse.json(q ? { total: 0, offset: 0, items: [], sectors: [], access: ACCESS, opened: [] }
        : { total: 1, offset: 0, items: [ZOHO], sectors: [], access: ACCESS, opened: [] })
    }))
    renderWithProviders(<CompanyDirectory />)
    await screen.findByRole('heading', { name: 'Zoho' })
    await userEvent.type(screen.getByLabelText('Search companies'), 'nothing')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText(/No companies match/)).toBeInTheDocument()
  })

  it('says when the month’s allowance is spent', async () => {
    server.use(http.get('*/api/portal/directory', () =>
      HttpResponse.json({ total: 1, offset: 0, items: [ZOHO], sectors: [], access: { ...ACCESS, used: 5 }, opened: [] })))
    renderWithProviders(<CompanyDirectory />)
    expect(await screen.findByText(/New ones open again on/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Upgrade to open more' })).toHaveAttribute('href', '/portal/subscription')
  })
})
