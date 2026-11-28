/**
 * pages/portal/HiringPatterns.tsx - published bar and campus history.
 */
import { beforeEach, describe, expect, it } from 'vitest'

import HiringPatterns from '@/pages/portal/HiringPatterns'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn } from '../../test/utils'

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('HiringPatterns', () => {
  it('shows what the company asks for, marked against the student, and its years at the college', async () => {
    server.use(http.get('*/api/portal/me/hiring-patterns/4', () => HttpResponse.json({
      company: 'Acme', selected_total: 3, you: { cgpa: 7.5, drives_with_cutoff: 2, cleared: 1 },
      published: {
        company: [{ label: 'CGPA 7+', ok: true }],
        roles: [{ id: 1, title: 'SDE Intern', role_type: 'internship', ctc_min: null, ctc_max: null, stipend: 30000, location: 'Pune',
          apply_deadline: null, criteria: [{ label: 'CGPA 8+', ok: false }] }],
      },
      history: [{ year: '2025-26', drives: 1, roles: ['Software Engineer'], branches: ['CSE'], applied: 12, selected: 3, upcoming: 0,
        ctc: { min: 6.5, max: 6.5 }, cgpa_cutoff: { min: 7, max: 7 }, max_backlogs: 0 }],
    })))
    renderWithProviders(<HiringPatterns companyId={4} />)
    expect(await screen.findByText('Eligibility and hiring at your college')).toBeInTheDocument()
    expect(screen.getByText('(you don’t meet this yet)')).toBeInTheDocument()
    expect(screen.getByText(/cleared the cutoff in 1 of 2 drives/)).toBeInTheDocument()
    expect(screen.getByText('2025-26')).toBeInTheDocument()
    expect(screen.getByText('6.5 LPA')).toBeInTheDocument()
  })
})
