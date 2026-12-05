/**
 * pages/legal/Contact.tsx - the public contact form.
 *
 * The page is one of the four compliance pages a payment gateway checks, and
 * the only one that does anything, so what is worth testing is what the visitor
 * is told: that a message went, that it did not, and that nothing is claimed
 * when the API says it failed.
 */
import { describe, expect, it } from 'vitest'

import Contact from '@/pages/legal/Contact'

import { HttpResponse, http, server } from '../../test/server'
import { renderWithProviders, screen, userEvent, waitFor } from '../../test/utils'

async function fillIn() {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/^Name/), 'Asha R')
  await user.type(screen.getByLabelText(/^Email/), 'asha@example.com')
  await user.type(screen.getByLabelText(/^Message/), 'Is MyJobCoach right for our college?')
  return user
}

describe('Contact', () => {
  it('confirms the message went, and clears the form', async () => {
    server.use(http.post('/api/contact', () => HttpResponse.json({ ok: true })))
    renderWithProviders(<Contact />)

    const user = await fillIn()
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    await waitFor(() => expect(screen.getByText(/your message is on its way/i)).toBeInTheDocument())
    // The form is gone, so a second click cannot send the same message twice.
    expect(screen.queryByRole('button', { name: 'Submit' })).not.toBeInTheDocument()
  })

  it('shows the API’s own reason when it refuses', async () => {
    server.use(
      http.post('/api/contact', () =>
        HttpResponse.json({ ok: false, error: 'That’s a few messages in a short time.' }),
      ),
    )
    renderWithProviders(<Contact />)

    const user = await fillIn()
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('a few messages in a short time'),
    )
    expect(screen.queryByText(/on its way/i)).not.toBeInTheDocument()
  })

  it('does not claim success when the request fails outright', async () => {
    server.use(http.post('/api/contact', () => HttpResponse.error()))
    renderWithProviders(<Contact />)

    const user = await fillIn()
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('could not be sent'))
    expect(screen.getByRole('alert')).toHaveTextContent('help@myjobcoach.in')
  })

  it('asks for the required fields before calling the API', async () => {
    // No handler registered: reaching the network would fail the test.
    renderWithProviders(<Contact />)
    const user = userEvent.setup()
    await user.type(screen.getByLabelText(/^Name/), 'Asha R')
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Please fill in your name, email and message.',
    )
  })
})
