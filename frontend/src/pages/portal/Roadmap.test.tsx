/**
 * pages/portal/Roadmap.tsx - the semester-wise roadmap.
 *
 * A typical curriculum must say it is typical; the current semester opens by
 * itself; milestones not yet done link to where to do them; the lighter areas
 * come with a suggestion.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import Roadmap from '@/pages/portal/Roadmap'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const LABELS = { problem_solving: 'Problem solving', critical_thinking: 'Critical thinking', creativity: 'Creativity', theory: 'Theory', programming: 'Programming', lab: 'Labs & hands-on' }
const DATA = {
  programme: 'B.Tech', branch: 'Computer Science', current: 2, total: 4, source: 'template', label: 'B.Tech / B.E. in Computer Science (typical)',
  semesters: [
    { semester: 1, stage: 'foundation', status: 'done', courses: [{ code: null, name: 'Programming Lab', credits: null, areas: ['programming', 'lab'] }] },
    { semester: 2, stage: 'build', status: 'current', courses: [{ code: 'CS201', name: 'Data Structures', credits: 4, areas: ['problem_solving', 'programming'] }] },
    { semester: 3, stage: 'prove', status: 'ahead', courses: [] },
    { semester: 4, stage: 'launch', status: 'ahead', courses: [] },
  ],
  stages: [
    { key: 'foundation', title: 'Foundations', about: 'Start.', milestones: [{ title: 'Set a career goal', done: true, link: '/portal/career' }] },
    { key: 'build', title: 'Build skills', about: 'Build.', milestones: [{ title: 'Take part in a hackathon or competition', done: false, link: '/portal/competitions' }] },
    { key: 'prove', title: 'Prove it', about: 'Prove.', milestones: [] },
    { key: 'launch', title: 'Launch', about: 'Go.', milestones: [] },
  ],
  profile: Object.entries(LABELS).map(([area, label]) => ({ area, label, score: area === 'programming' ? 2 : 0, share: area === 'programming' ? 1 : 0 })),
  profile_upto: 2,
  suggestions: [{ area: 'creativity', label: 'Creativity', text: 'Build a project or enter a hackathon', link: '/portal/competitions' }],
  area_labels: LABELS,
  own_count: 0,
  template: { key: 'btech_cse', label: 'B.Tech / B.E. in Computer Science (typical)' },
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
  server.use(http.get('*/api/portal/me/roadmap', () => HttpResponse.json(DATA)))
})

describe('Roadmap', () => {
  it('shows the typical curriculum honestly, opens the current semester, and links what is left', async () => {
    renderWithProviders(<Roadmap />)
    expect(await screen.findByText(/a typical B.Tech \/ B.E. in Computer Science has/)).toBeInTheDocument()
    expect(screen.getByText('You are here')).toBeInTheDocument()
    expect(screen.getByText('Data Structures')).toBeInTheDocument()          // current semester is open
    expect(screen.queryByText('Programming Lab')).not.toBeInTheDocument()   // past one is closed
    await userEvent.click(screen.getByRole('button', { name: /Semester 1/ }))
    expect(screen.getByText('Programming Lab')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Take part in a hackathon or competition' })).toHaveAttribute('href', '/portal/competitions')
    expect(screen.queryByRole('link', { name: 'Set a career goal' })).not.toBeInTheDocument()  // done: not a link
    expect(screen.getByText('Creativity is lighter in your courses')).toBeInTheDocument()
  })

  it('a student can add their own courses, which replace the typical list', async () => {
    const sent: unknown[] = []
    server.use(http.post('*/api/portal/me/roadmap/courses', async ({ request }) => {
      sent.push(await request.json())
      return HttpResponse.json({
        ...DATA, source: 'student', label: 'Your courses', own_count: 1,
        semesters: DATA.semesters.map((s) => (s.semester === 2
          ? { ...s, courses: [{ id: 41, mine: true, code: null, name: 'Compiler Design', credits: null, areas: ['theory'] }] } : s)),
      })
    }))
    renderWithProviders(<Roadmap />)
    await userEvent.click(await screen.findByRole('button', { name: 'Add my courses' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Add courses to semester 2' }), 'Compiler Design')
    await userEvent.click(screen.getByRole('button', { name: 'Add to semester 2' }))
    expect(sent).toEqual([{ semester: 2, names: ['Compiler Design'] }])
    expect(await screen.findByRole('button', { name: 'Remove Compiler Design' })).toBeInTheDocument()
    expect(screen.queryByText(/a typical B.Tech/)).not.toBeInTheDocument()
  })
})
