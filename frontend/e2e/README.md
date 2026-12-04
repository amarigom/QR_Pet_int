# Pruebas Playwright

Desde `frontend`, instala las dependencias y Chromium, y ejecuta:

```powershell
npm ci
npx playwright install chromium
npm run e2e
```

Para un solo dispositivo: `npm run e2e -- --project=desktop` (también `tablet`
y `mobile`). Para abrir la interfaz interactiva: `npm run e2e:ui`.

Las pruebas arrancan un servidor Next.js en el puerto 3107, que debe estar
libre. Simulan las respuestas de la API y la geolocalización: no prueban el
backend real, la autorización del servidor ni la persistencia en base de datos.
El informe HTML queda en `playwright-report`.
