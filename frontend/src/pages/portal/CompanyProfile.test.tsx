/**
 * pages/portal/CompanyProfile.tsx - one employer's page.
 *
 * The "How to apply officially" section is the part a student acts on, and
 * the part a scam would imitate: it must list the company's own channels,
 * say which domain a genuine email comes from, and link the company's own
 * fraud warning - and a locked profile must show none of it.
 */
import { beforeEach, describe, expect, it } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

import CompanyProfile from '@/pages/portal/CompanyProfile'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, render, screen, setHost, signIn } from '../../test/utils'

const ACCESS = { plan: 'free', used: 1, limit: 5, resets_on: '2026-12-01' }
const FULL = {
  locked: false, access: ACCESS, id: 3, name: 'Infosys', sector: 'IT Services', about: null, products_services: null,
  headquarters: null, locations: null, size: null, tech_stack: null, website: 'https://www.infosys.com',
  careers_url: 'https://career.infosys.com/jobs', engineering_blog_url: null, official_domain: 'infosys.com',
  recruitment_channels: [
    { kind: 'campus_programme', label: 'InfyTQ', url: 'https://infytq.infosys.com', note: 'For final-year students' },
    { kind: 'email', label: 'Official recruitment email', email: 'campus@infosys.com' },
    { kind: 'fraud_notice', label: 'Fraud warning', url: 'https://www.infosys.com/fraud' },
  ],
  developments: [], openings: [], on_campus: null,
}

function renderAt(id: number) {
  return render(
    <MemoryRouter initialEntries={[`/portal/companies/${id}`]}>
      <Routes><Route path="/portal/companies/:id" element={<CompanyProfile />} /></Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  setHost('students.myplacements.in')
  signIn(fakeUser({ role: 'student', college_id: null }))
})

describe('CompanyProfile', () => {
  it('lists the official channels and how to spot a fake', async () => {
    server.use(http.get('*/api/portal/directory/3', () => HttpResponse.json(FULL)))
    renderAt(3)
    expect(await screen.findByRole('heading', { name: 'How to apply officially' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /InfyTQ/ })).toHaveAttribute('href', 'https://infytq.infosys.com')
    expect(screen.getByText('For final-year students')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Official recruitment email' })).toHaveAttribute('href', 'mailto:campus@infosys.com')
    expect(screen.getByText('@infosys.com')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /own warning about fake offers/ })).toHaveAttribute('href', 'https://www.infosys.com/fraud')
  })

  it('shows no channels on a locked profile', async () => {
    server.use(http.get('*/api/portal/directory/4', () => HttpResponse.json({
      locked: true, id: 4, name: 'Wipro', sector: null, headquarters: null, locations: null, about: null,
      message: "You've used this month's company profiles (5 on the Free plan).", access: { ...ACCESS, used: 5 }, on_campus: null,
    })))
    renderAt(4)
    expect(await screen.findByText(/5 on the Free plan/)).toBeInTheDocument()
    expect(screen.queryByText('How to apply officially')).not.toBeInTheDocument()
  })
})
