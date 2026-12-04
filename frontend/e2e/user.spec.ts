import { test, expect, mockBackend, loginAs, expectNoHorizontalScroll } from './fixtures'

test.describe('Usuario', () => {
  test('login correcto lleva al dashboard', async ({ page }) => {
    await mockBackend(page, 'user')
    await page.goto('/auth/login')
    await page.getByLabel('Correo Electronico').fill('ana@test.com')
    await page.getByLabel('Contrasena').fill('secreto123')
    await page.getByRole('button', { name: 'Iniciar Sesion' }).click()
    await expect(page).toHaveURL(/\/dashboard/)
    expect(await page.evaluate(() => localStorage.getItem('token'))).toBe('tok-user')
  })

  test('login con credenciales inválidas no inicia sesión', async ({ page }) => {
    await mockBackend(page, 'user')
    await page.goto('/auth/login')
    await page.getByLabel('Correo Electronico').fill('ana@test.com')
    await page.getByLabel('Contrasena').fill('wrong')
    await page.getByRole('button', { name: 'Iniciar Sesion' }).click()
    await expect(page.getByText('Credenciales inválidas')).toBeVisible()
    await expect(page).toHaveURL(/\/auth\/login/)
  })

  test('dashboard muestra resumen y mascotas', async ({ page }) => {
    await mockBackend(page, 'user')
    await loginAs(page, 'user')
    await page.goto('/dashboard')
    await expect(page.getByRole('heading', { name: 'Mi Panel' })).toBeVisible()
    await expect(page.getByText('Canela').first()).toBeVisible()
    await expect(page.getByText('Rogelio').first()).toBeVisible()
    await expectNoHorizontalScroll(page)
  })

  test('listado de mascotas y navegación al detalle', async ({ page }) => {
    await mockBackend(page, 'user')
    await loginAs(page, 'user')
    await page.goto('/dashboard/pets')
    await expect(page.getByText('Canela').first()).toBeVisible()
    await expect(page.getByText('Rogelio').first()).toBeVisible()
    await page.getByRole('link', { name: /Canela/ }).click()
    await expect(page).toHaveURL(/\/dashboard\/pets\/p-1/, { timeout: 30_000 })
    await expect(page.getByText('Mestiza').first()).toBeVisible()
    await expectNoHorizontalScroll(page)
  })

  test('mapa de escaneos renderiza solo escaneos con GPS', async ({ page }) => {
    await mockBackend(page, 'user')
    await loginAs(page, 'user')
    await page.goto('/dashboard/map')
    await expect(page.locator('.leaflet-container')).toBeVisible()
    await expect(page.locator('.leaflet-marker-icon')).toHaveCount(1)
    await expectNoHorizontalScroll(page)
  })

  test('usuario común no accede al panel admin', async ({ page }) => {
    await mockBackend(page, 'user')
    await loginAs(page, 'user')
    await page.goto('/dashboard/admin')
    await expect(page).toHaveURL(/\/dashboard$/, { timeout: 30_000 })
  })

  test('sin sesión el dashboard pide iniciar sesión', async ({ page }) => {
    await mockBackend(page, 'user')
    await page.goto('/dashboard')
    await expect(page.getByText('Debes iniciar sesión para ver esta página.')).toBeVisible()
    await expect(page.getByRole('link', { name: 'Ir al Login' })).toBeVisible()
  })
})

test.describe('Escaneo público de QR (transeúnte)', () => {
  test('guarda la geolocalización con PATCH /scans/{id}/location', async ({ page, context }) => {
    const { calls } = await mockBackend(page, 'user')
    await context.grantPermissions(['geolocation'])
    await context.setGeolocation({ latitude: -37.32, longitude: -59.13 })

    await page.goto('/scan/QR-CANELA')
    await expect(page.getByText('Canela').first()).toBeVisible()
    await expect(page.getByText('Tu ubicación fue enviada automáticamente al dueño.')).toBeVisible()

    const patch = calls.find((c) => c.method === 'PATCH' && c.path.endsWith('/location'))
    expect(patch).toBeTruthy()
    expect(patch!.body).toEqual({ latitud: -37.32, longitud: -59.13 })
    expect(calls.some((c) => c.method === 'POST' && c.path === '/scans/process/QR-CANELA')).toBe(true)
  })

  test('si deniega el permiso muestra aviso y no envía coordenadas', async ({ page, context }) => {
    const { calls } = await mockBackend(page, 'user')
    await context.clearPermissions()
    await page.goto('/scan/QR-CANELA')
    await expect(page.getByText(/No se pudo guardar tu ubicación/)).toBeVisible()
    expect(calls.some((c) => c.path.endsWith('/location'))).toBe(false)
  })

  test('QR antiguo /s/{codigo} redirige al flujo moderno', async ({ page, context }) => {
    await mockBackend(page, 'user')
    await context.grantPermissions(['geolocation'])
    await context.setGeolocation({ latitude: 10, longitude: 20 })
    await page.goto('/s/QR-CANELA')
    await expect(page).toHaveURL(/\/scan\/QR-CANELA/)
  })

  test('QR libre sin sesión pide iniciar sesión', async ({ page }) => {
    await mockBackend(page, 'user')
    await page.goto('/scan/LIBRE')
    await expect(page).toHaveURL(/\/auth\/login\?redirect=/)
  })

  test('QR inexistente muestra error', async ({ page }) => {
    await mockBackend(page, 'user')
    await page.goto('/scan/INVALIDO')
    await expect(page.getByText('QR no existe')).toBeVisible()
  })
})

