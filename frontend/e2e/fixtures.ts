import { test as base, expect, type Page, type Route } from '@playwright/test'

export const API = '**/api/v1'

export const USER = {
  id: 'u-1', nombre: 'Ana Usuario', email: 'ana@test.com', rol: 'usuario', telefono: '5492494000000',
}
export const ADMIN = {
  id: 'a-1', nombre: 'Admin Root', email: 'admin@test.com', rol: 'admin', telefono: '5492494111111',
}

export const PETS = [
  {
    id: 'p-1', usuario_id: 'u-1', nombre: 'Canela', especie: 'perro', estado: 'activo', raza: 'Mestiza',
    color: 'Marrón', edad_aproximada: '5 años', foto_url: null, notas: 'Medicada',
    created_at: '2026-04-01T10:00:00', qr: { id: 'q-1', codigo: 'QR-CANELA', estado: 'activo' },
    ultimo_escaneo: null,
  },
  {
    id: 'p-2', usuario_id: 'u-1', nombre: 'Rogelio', especie: 'gato', estado: 'activo', raza: null,
    color: null, edad_aproximada: null, foto_url: null, notas: null,
    created_at: '2026-04-02T10:00:00', qr: null, ultimo_escaneo: null,
  },
]

export const SCANS = [
  {
    id: 's-1', qr_codigo: 'QR-CANELA', pet_name: 'Canela', mascota_nombre: 'Canela',
    latitud: -37.32, longitud: -59.13, direccion_aproximada: 'Tandil, Buenos Aires',
    created_at: '2026-04-10T12:00:00',
  },
  {
    id: 's-2', qr_codigo: 'QR-CANELA', pet_name: 'Canela', mascota_nombre: 'Canela',
    latitud: null, longitud: null, direccion_aproximada: 'Ubicación aproximada',
    created_at: '2026-04-11T12:00:00',
  },
]

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

/** Registra un backend simulado; `role` decide quién es el usuario de /auth/me. */
export async function mockBackend(page: Page, role: 'user' | 'admin' = 'user') {
  const me = role === 'admin' ? ADMIN : USER
  const calls: { method: string; path: string; body: any }[] = []

  await page.route(`${API}/**`, async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname.replace('/api/v1', '')
    const method = req.method()
    let body: any = null
    try { body = req.postDataJSON() } catch { body = req.postData() }
    calls.push({ method, path, body })

    if (method === 'OPTIONS') return route.fulfill({ status: 204 })

    if (path === '/auth/login') {
      const params = new URLSearchParams(req.postData() ?? '')
      if (params.get('password') === 'wrong') return json(route, { detail: 'Credenciales inválidas' }, 401)
      return json(route, { access_token: `tok-${role}`, token_type: 'bearer', user: me })
    }
    if (path === '/auth/me') return json(route, me)

    if (path === '/dashboard/user') {
      return json(route, {
        summary: { total_pets: PETS.length, active_qrs: 1 }, pets: PETS, recent_scans: SCANS,
      })
    }
    if (path === '/dashboard/admin' || path === '/admin/stats') {
      return json(route, {
        users_count: 12, pets_count: 30, qrs_count: 50, scans_count: 99, scans_by_day: [],
      })
    }
    if (path === '/pets') {
      return json(route, { items: PETS, total: PETS.length, page: 1, limit: 100, pages: 1 })
    }
    const petMatch = path.match(/^\/pets\/(p-\d)$/)
    if (petMatch) return json(route, PETS.find((p) => p.id === petMatch[1]))
    if (/^\/pets\/p-\d\/veterinarias$/.test(path)) return json(route, [])
    if (/^\/clinical-studies\/pet\/p-\d$/.test(path)) return json(route, [])

    if (path === '/scans') return json(route, { items: SCANS, total: SCANS.length, page: 1, limit: 200, pages: 1 })
    if (path === '/qr') return json(route, { items: [], total: 0, page: 1, limit: 20, pages: 0 })
    if (path === '/admin/users') return json(route, { items: [USER, ADMIN], total: 2 })
    if (path === '/admin/pets') return json(route, { items: PETS, total: PETS.length })

    if (path.startsWith('/qr/check/')) {
      const code = path.split('/').pop()
      if (code === 'LIBRE') return json(route, { available: true, message: 'Disponible' })
      if (code === 'INVALIDO') return json(route, { message: 'QR no existe' }, 404)
      return json(route, { available: false, has_pet: true, message: 'Asignado' })
    }
    if (path.startsWith('/scans/process/')) {
      return json(route, {
        scan_id: '11111111-1111-1111-1111-111111111111',
        pet: { id: 'p-1', nombre: 'Canela', especie: 'perro', estado: 'activo', raza: 'Mestiza', foto_url: null, notas: 'Medicada' },
        owner: { nombre: 'Ana', telefono: '5492494000000' },
      }, 201)
    }
    if (/^\/scans\/[^/]+\/location$/.test(path)) return json(route, { ok: true })

    return json(route, { detail: `Solicitud no simulada: ${method} ${path}` }, 500)
  })

  return { calls }
}

/** Deja la sesión iniciada sin pasar por el formulario. */
export async function loginAs(page: Page, role: 'user' | 'admin') {
  const user = role === 'admin' ? ADMIN : USER
  await page.addInitScript(([token, u, mode]) => {
    localStorage.setItem('token', token as string)
    localStorage.setItem('auth_user', u as string)
    localStorage.setItem('enModoUsuario', mode as string)
  }, [`tok-${role}`, JSON.stringify(user), role === 'admin' ? 'false' : 'true'])
}

/** Verifica que la página no desborda horizontalmente. */
export async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow).toBeLessThanOrEqual(1)
}

export const test = base
export { expect }
