/**
 * pages/portal/GitHubCard.tsx - linking GitHub and turning repositories into projects.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import GitHubCard from '@/pages/portal/GitHubCard'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const LINKED = {
  linked: true, username: 'Asha-Dev', name: 'Asha', avatar_url: null, profile_url: 'https://github.com/Asha-Dev',
  public_repos: 2, followers: 1, verified: false, verify_code: 'mp-abc123', synced_at: '2026-11-28T10:00:00', last_error: null,
  languages: [{ language: 'Python', repos: 1 }],
  repos: [
    { id: 5, name: 'campus-bus-tracker', description: 'Live bus times', url: 'https://github.com/Asha-Dev/campus-bus-tracker', homepage: null,
      language: 'Python', topics: [], stars: 3, forks: 0, fork: false, archived: false, pushed_at: '2026-10-01T10:00:00', project_id: null },
    { id: 6, name: 'dotfiles', description: null, url: 'https://github.com/Asha-Dev/dotfiles', homepage: null,
      language: 'Shell', topics: [], stars: 0, forks: 0, fork: true, archived: false, pushed_at: null, project_id: null },
  ],
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
})

describe('GitHubCard', () => {
  it('links a username, asks for the bio code, hides forks and adds a project', async () => {
    let linked = false
    const sent: unknown[] = []
    server.use(
      http.get('*/api/portal/me/github', () => HttpResponse.json(linked ? LINKED : { linked: false })),
      http.post('*/api/portal/me/github', async ({ request }) => { sent.push(await request.json()); linked = true; return HttpResponse.json(LINKED) }),
      http.post('*/api/portal/me/github/repos/5/project', () => HttpResponse.json(
        { achievement_id: 9, ...LINKED, repos: [{ ...LINKED.repos[0], project_id: 9 }, LINKED.repos[1]] }, { status: 201 })),
    )
    const added = vi.fn()
    renderWithProviders(<GitHubCard onProjectAdded={added} />)
    await userEvent.type(await screen.findByRole('textbox', { name: 'GitHub username' }), 'github.com/Asha-Dev')
    await userEvent.click(screen.getByRole('button', { name: 'Link GitHub' }))
    expect(sent).toEqual([{ username: 'github.com/Asha-Dev' }])
    expect(await screen.findByText('mp-abc123')).toBeInTheDocument()
    expect(screen.queryByText('dotfiles')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Show 1 fork' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Add campus-bus-tracker as a project' }))
    expect(await screen.findByText('In your projects')).toBeInTheDocument()
    expect(added).toHaveBeenCalled()
  })
})
