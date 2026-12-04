import { test, expect } from '@playwright/test'
import { ProductDetailPage } from '../pages/ProductDetailPage'

test.describe('Catálogo de Productos PetQR / Le Plop', () => {
  test('permite seleccionar color y actualiza el mensaje de WhatsApp', async ({ page }) => {
    const productPage = new ProductDetailPage(page)
    await productPage.goto('medallas-pet-qr')

    await expect(productPage.heading).toHaveText('Medallas Pet QR')

    await productPage.selectColor('Medalla Circular Standard', 'Rosa Pastel')

    const card = productPage.getProductCard('Medalla Circular Standard')
    await expect(card.getByText('Color / Diseño: Rosa Pastel')).toBeVisible()

    const waLink = productPage.getWhatsAppLink('Medalla Circular Standard')
    await expect(waLink).toHaveAttribute('href', /wa\.me\/5492494630750/)
    await expect(waLink).toHaveAttribute('href', /Rosa%20Pastel/)
  })

  test('deshabilita selector de tamaño y color cuando el producto tiene opción única', async ({ page }) => {
    const productPage = new ProductDetailPage(page)
    await productPage.goto('medallas-twit-nfc-qr')

    const card = productPage.getProductCard('Medalla Escudo Clínico NFC')

    await expect(card.getByText('Tamaño único')).toBeVisible()
    await expect(card.getByText('Color único')).toBeVisible()
    await expect(card.getByTestId('size-option-25 mm x 28 mm')).toBeDisabled()
    await expect(card.getByTestId('color-option-Negro con etiqueta roja')).toBeDisabled()
  })

  test('retorna 404 para una colección inexistente', async ({ page }) => {
    const response = await page.goto('/products/coleccion-inexistente')
    expect(response?.status()).toBe(404)
  })
})
