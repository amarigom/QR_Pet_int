import { test, expect, mockBackend, loginAs, expectNoHorizontalScroll } from './fixtures'

test.describe('Administrador', () => {
  test.beforeEach(async ({ page }) => {
    await mockBackend(page, 'admin')
    await loginAs(page, 'admin')
  })

  test('accede al dashboard admin', async ({ page }) => {
    await page.goto('/dashboard/admin')
    await expect(page).toHaveURL(/\/dashboard\/admin/)
    await expect(page.getByText('Cargando admin...')).toBeHidden()
    await expectNoHorizontalScroll(page)
  })

  test('monitoreo de escaneos muestra mapa con marcador y lista', async ({ page }) => {
    await page.goto('/dashboard/admin/scans')
    await expect(page.getByRole('heading', { name: 'Monitoreo de Escaneos' })).toBeVisible()
    await expect(page.getByText('1 coordenadas detectadas')).toBeVisible()
    await expect(page.locator('.leaflet-container')).toBeVisible()
    await expect(page.locator('.leaflet-marker-icon')).toHaveCount(1)
    await expectNoHorizontalScroll(page)
  })

  for (const [path, name] of [
    ['/dashboard/admin/users', 'usuarios'],
    ['/dashboard/admin/pets', 'mascotas'],
    ['/dashboard/admin/qr', 'códigos QR'],
  ] as const) {
    test(`carga la sección de ${name} sin desbordar`, async ({ page }) => {
      await page.goto(path)
      await expect(page).toHaveURL(new RegExp(path))
      await expect(page.locator('body')).not.toContainText('Application error')
      await expectNoHorizontalScroll(page)
    })
  }

  test('lista de usuarios muestra a los usuarios', async ({ page }) => {
    await page.goto('/dashboard/admin/users')
    await expect(page.getByText('ana@test.com').first()).toBeVisible()
  })
})
