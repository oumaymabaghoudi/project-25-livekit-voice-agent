import { expect, test } from '@playwright/test'

const json = (body: unknown, status = 200) => ({
  status,
  contentType: 'application/json',
  body: JSON.stringify(body),
})

test('join, book, disconnect, and return to the pre-call view', async ({
  page,
}) => {
  let reservations: Record<string, unknown>[] = []

  await page.route(/\/api\/session$/, (route) =>
    route.fulfill(
      json({ auth_required: false, authenticated: true }),
    ),
  )
  await page.route(/\/api\/reservations$/, (route) =>
    route.fulfill(json(reservations)),
  )
  await page.route(/\/api\/token$/, (route) => {
    reservations = [
      {
        id: 1,
        name: 'Test Caller',
        date: '2027-06-15',
        time: '10:00',
        session_id: 'room-e2e',
        created_at: null,
      },
    ]
    return route.fulfill(
      json(
        {
          server_url: 'ws://stub',
          participant_token: 'stub-token',
          room_name: 'room-e2e',
        },
        201,
      ),
    )
  })

  await page.goto('/')
  await expect(page.getByTestId('voice-start')).toBeEnabled()
  await page.getByTestId('voice-start').click()

  await expect(page.getByTestId('livekit-room-stub')).toBeVisible()
  await expect(page.getByText('Session live')).toBeVisible()
  await expect(page.getByRole('status')).toContainText('Listening')

  await page.getByRole('button', { name: 'End' }).click()

  await expect(page.getByTestId('voice-start')).toBeVisible()
  await expect(page.getByText('Session live')).toHaveCount(0)
  await expect(page.getByRole('table').getByText('Test Caller')).toBeVisible()
})

test('sign-in gate blocks the start button until authenticated', async ({
  page,
}) => {
  let authenticated = false

  await page.route(/\/api\/reservations$/, (route) => route.fulfill(json([])))
  await page.route(/\/api\/session$/, (route) => {
    if (route.request().method() === 'POST') {
      authenticated = true
      return route.fulfill(json({ ok: true, expires_in: 3600 }))
    }
    return route.fulfill(
      json({ auth_required: true, authenticated }),
    )
  })

  await page.goto('/')

  await expect(page.getByTestId('session-login')).toBeVisible()
  await expect(page.getByTestId('voice-start')).toBeDisabled()

  await page.getByTestId('session-passphrase').fill('demo-pass')
  await page.getByTestId('session-submit').click()

  await expect(page.getByTestId('session-login')).toHaveCount(0)
  await expect(page.getByTestId('voice-start')).toBeEnabled()
})
