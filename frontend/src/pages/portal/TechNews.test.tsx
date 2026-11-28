/**
 * pages/portal/TechNews.tsx - the student's MyTechRadar page.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import TechNews from '@/pages/portal/TechNews'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const ITEM = {
  id: 1, company: 'Zeta Labs', title: 'Vector search', summary: 'They rebuilt search.', source_url: 'https://zeta.example/blog/1',
  source_name: 'Zeta engineering', source_type: 'engineering_blog', published_on: '2026-11-01', retrieved_at: '2026-11-02T00:00:00',
  concepts: [], skills: ['Python', 'Rust'], maturity: 'production', suggested_project: 'Build a tiny vector index', hidden: false,
  you_know: ['Python'], to_learn: ['Rust'], yours: true,
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('TechNews', () => {
  it('shows the news, marks known skills and switches scope', async () => {
    const asked: (string | null)[] = []
    server.use(http.get('*/api/portal/tech-news', ({ request }) => {
      const scope = new URL(request.url).searchParams.get('scope')
      asked.push(scope)
      return HttpResponse.json({
        scope: scope ?? 'targets', counts: { targets: 1, college: 0, all: 4 }, has_targets: true, has_college: true,
        items: scope === 'all' ? [] : [ITEM], total: scope === 'all' ? 0 : 1, page: 0, page_size: 20,
        companies: [{ name: 'Zeta Labs', count: 1 }], skills: [{ name: 'Python', count: 1 }],
      })
    }))
    renderWithProviders(<TechNews />)
    expect(await screen.findByText('Vector search')).toBeInTheDocument()
    expect(screen.getByText('You know Python')).toBeInTheDocument()
    expect(screen.getByText('· your target')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: /All employers/ }))
    expect(await screen.findByText('No news here yet')).toBeInTheDocument()
    expect(asked).toEqual([null, 'all'])
  })
})
