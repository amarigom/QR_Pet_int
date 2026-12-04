import { type Page, type Locator } from '@playwright/test'

export class ProductDetailPage {
  readonly page: Page
  readonly heading: Locator
  readonly backToShopLink: Locator

  constructor(page: Page) {
    this.page = page
    this.heading = page.getByRole('heading', { level: 1 })
    this.backToShopLink = page.getByRole('link', { name: /volver al shop/i })
  }

  async goto(slug: string) {
    await this.page.goto(`/products/${slug}`)
  }

  getProductCard(productName: string): Locator {
    return this.page.getByTestId(`product-card-${productName}`)
  }

  async selectColor(productName: string, colorName: string) {
    const card = this.getProductCard(productName)
    await card.getByTestId(`color-option-${colorName}`).click()
  }

  getWhatsAppLink(productName: string): Locator {
    const card = this.getProductCard(productName)
    return card.getByRole('link', { name: /pedir por whatsapp/i })
  }
}
