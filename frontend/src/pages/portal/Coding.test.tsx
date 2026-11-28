/**
 * pages/portal/Coding.tsx - the problem list and the solver. The runner itself
 * needs a real browser (Web Workers, WebAssembly); here it is a stand-in.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { HttpResponse, http, server } from '../../test/server'
import { fakeUser, renderWithProviders, screen, setHost, signIn, userEvent } from '../../test/utils'

const runCode = vi.fn()
vi.mock('react-router-dom', async (orig) => ({ ...(await orig<typeof import('react-router-dom')>()), useParams: () => ({ slug: 'pair-sum' }) }))
vi.mock('@/lib/codeRunner', () => ({ runCode: (...a: unknown[]) => runCode(...a), warmUp: () => undefined }))

const { default: Coding, CodingProblem } = await import('@/pages/portal/Coding')

const PROBLEM = {
  slug: 'pair-sum', title: 'Pair that adds up', difficulty: 'easy', topics: ['Arrays'], statement: 'Find the pair.', notes: null,
  function: 'pair_sum', params: [{ name: 'nums', type: 'list[int]', about: 'numbers' }, { name: 'target', type: 'int', about: 'sum' }],
  tests: [{ args: [[2, 7], 9], expected: [0, 1] }, { args: [[3, 3], 6], expected: [0, 1] }], examples: 1,
  starter: { python: 'def pair_sum(nums, target):\n    pass\n', javascript: 'function pair_sum(nums, target) {\n}\n' }, saved: {},
}

beforeEach(() => {
  setHost('rit.myplacements.in')
  signIn(fakeUser({ role: 'student' }))
  runCode.mockReset()
})

describe('Coding', () => {
  it('lists the problems with progress', async () => {
    server.use(http.get('*/api/portal/coding', () => HttpResponse.json({
      problems: [{ slug: 'pair-sum', title: 'Pair that adds up', difficulty: 'easy', topics: ['Arrays'], solved: true, tried: true }],
      solved: 1, total: 16, languages: ['python', 'javascript'],
    })))
    renderWithProviders(<Coding />)
    expect(await screen.findByText('You’ve solved 1 of 16.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Pair that adds up/ })).toHaveAttribute('href', '/portal/coding/pair-sum')
  })

  it('runs the code, shows the failures and saves the result', async () => {
    const sent: unknown[] = []
    server.use(
      http.get('*/api/portal/coding/pair-sum', () => HttpResponse.json(PROBLEM)),
      http.put('*/api/portal/coding/pair-sum/attempt', async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ ...PROBLEM, saved: { python: { code: 'x', passed: 1, total: 2, solved: false, updated_at: '2026-11-28T00:00:00' } } })
      }),
    )
    runCode.mockResolvedValue({ results: [{ ok: true, got: '[0, 1]' }, { ok: false, got: 'null' }], output: '' })
    renderWithProviders(<CodingProblem />)
    expect(await screen.findByText('pair_sum([2,7], 9) → [0,1]')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Run tests' }))
    expect(await screen.findByText('1 of 2 tests passed')).toBeInTheDocument()
    expect(screen.getByText(/expected \[0,1\], got null/)).toBeInTheDocument()
    expect(runCode).toHaveBeenCalledWith('python', PROBLEM.starter.python, 'pair_sum', PROBLEM.tests)
    expect(sent).toEqual([{ language: 'python', code: PROBLEM.starter.python, passed: 1, total: 2 }])
    await userEvent.click(screen.getByRole('tab', { name: 'JavaScript' }))
    expect(screen.getByRole('textbox', { name: 'JavaScript code' })).toHaveValue(PROBLEM.starter.javascript)
  })
})
