# Documentación técnica de PetQR

PetQR combina un frontend Next.js con una API FastAPI para gestionar mascotas,
medallas QR, escaneos y herramientas para veterinarias. Esta guía describe el
estado del código de este repositorio; la referencia completa de endpoints y
esquemas está en `/docs` y `/redoc` cuando el backend está en ejecución.

## Documentación relacionada

- [README del proyecto](../README.md): instalación general y despliegue.
- [README del backend](./README.md): detalles de escaneos, vínculos, turnos,
  recordatorios y asistente.
- [Pruebas Playwright](../frontend/e2e/README.md): ejecución y alcance.
- [Resumen ejecutivo](./RESUMEN_EJECUTIVO.md),
  [guía de refactorización](./REFACTORING_GUIDE.md) y
  [sugerencias de mejora](./IMPROVEMENT_SUGGESTIONS.md): documentos históricos;
  contrastar sus ejemplos con el código actual.

## Estructura y arquitectura

```text
frontend/                     Next.js, componentes, clientes API y pruebas e2e
QR_PET_Backend/
├── main.py                   Aplicación ASGI y ciclo de vida
├── app/
│   ├── api/v1/endpoints/     Rutas HTTP por dominio
│   ├── core/                 BD, autenticación, correo y excepciones
│   ├── models/               Modelos SQLAlchemy
│   ├── repositories/         Consultas y persistencia
│   ├── schemas/              Contratos Pydantic
│   └── services/             Reglas de negocio e integraciones
├── alembic/                  Migraciones
├── static/                   Recursos estáticos
└── tests/                    Pruebas pytest
```

La API agrupa sus rutas bajo `/api/v1`. Los endpoints inyectan la sesión y el
usuario cuando corresponde; los servicios coordinan la lógica y los repositorios
consultan PostgreSQL mediante SQLAlchemy asíncrono y `asyncpg`. El frontend usa
React, TypeScript y Tailwind CSS.

## Configuración y ejecución

Se necesitan Python compatible con `requirements.txt`, Node.js/npm y PostgreSQL.
Las funciones vectoriales requieren la extensión `pgvector`. Para instalar:

```powershell
cd QR_PET_Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Configurar `QR_PET_Backend/.env` con valores propios, sin subir credenciales al
repositorio:

- `DATABASE_URL`: URL SQLAlchemy asíncrona de PostgreSQL, por ejemplo
  `postgresql+asyncpg://usuario:contraseña@localhost:5432/petqr`.
- `JWT_SECRET`: secreto seguro para JWT.
- `REDIS_URL`: conexión compartida `rediss://...` o `redis://...` para limitar
  intentos de autenticación; obligatoria en Vercel y entornos no locales.
- `FRONTEND_URL`: URL del frontend.
- `SMTP_USER`, `SMTP_PASSWORD`, y opcionalmente `SMTP_SERVER` y `SMTP_PORT`:
  configuración del correo.
- `GEMINI_API_KEY`: para funciones de IA y embeddings.
- `WHATSAPP_ACCESS_TOKEN` y `WHATSAPP_PHONE_NUMBER_ID`: habilitan las
  integraciones de WhatsApp; las plantillas y zona horaria son configurables.
- `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` y `R2_ACCOUNT_ID` o
  `R2_ENDPOINT_URL`, además de `R2_BUCKET_NAME`: almacenamiento de estudios
  clínicos compatible con S3.

Las integraciones externas requieren su configuración y permisos correspondientes.
Para migrar y ejecutar la API:

```powershell
alembic upgrade head
uvicorn main:app --reload
```

La API suele quedar en `http://localhost:8000`; Swagger y ReDoc están en
`http://localhost:8000/docs` y `http://localhost:8000/redoc`. El backend expone
los recursos de `static/` bajo `/static`.

En otra terminal, desde la raíz:

```powershell
cd frontend
npm ci
npm run dev
```

Configurar `NEXT_PUBLIC_API_URL` en `frontend/.env.local` con el origen del
backend o con su URL terminada en `/api/v1`. Para la página pública de escaneo,
usar la URL completa de la API, por ejemplo `http://localhost:8000/api/v1`.
No colocar secretos en variables `NEXT_PUBLIC_*`.

## API: rutas principales

Todas las rutas siguientes incluyen el prefijo `/api/v1`. La tabla es un resumen;
consultar Swagger para parámetros, respuestas y autorización de cada operación.

| Dominio | Rutas principales |
| --- | --- |
| Autenticación | `POST /auth/register`, `POST /auth/login`, `POST /auth/activate-account`, `GET` y `PUT /auth/me`, `POST /auth/register-veterinario` |
| Mascotas | `POST` y `GET /pets`, `GET`, `PATCH` y `DELETE /pets/{pet_id}`, `GET /pets/stats/summary` |
| Vínculos | `GET /pets/veterinarias/buscar`, `GET` y `POST /pets/{pet_id}/veterinarias`, `DELETE /pets/{pet_id}/veterinarias/{veterinario_id}` |
| Medallas | `GET /qr/check/{code}`, `POST /qr/activate`, `POST /pets/{pet_id}/qr`; administración: `GET /qr`, `DELETE /qr/{qr_id}`, `POST /admin/qr/generate` |
| Escaneos | `POST /scans/process/{codigo_qr}`, `PATCH /scans/{scan_id}/location`, `PUT /scans/{scan_id}`, `GET /scans`, `GET /scans/pet/{pet_id}` |
| Paneles | `GET /dashboard/user`, `GET /dashboard/admin`, `GET /dashboard/veterinario` |
| Administración | `GET /admin/stats`, `GET /admin/users`, `GET /admin/pets`, `PATCH /admin/qrs/{codigo}/status` |
| Veterinaria | `POST /veterinario/clientes`, `PUT /veterinario/perfil/logo`, `GET /scans/veterinario/qr/{codigo_qr}` |
| Estudios | `POST /clinical-studies/`, `GET /clinical-studies/pet/{pet_id}`, `GET /clinical-studies/{study_id}/access` |
| Agenda e historias | Rutas bajo `/turnos` y `/historias-clinicas` |
| Conocimiento e IA | Rutas bajo `/conocimiento` y `/vectors` |

El login usa `application/x-www-form-urlencoded`, con el correo en `username` y
la contraseña en `password`. Las rutas protegidas usan el token Bearer; los
permisos deben comprobarse en el backend, no solo en la interfaz.

`POST /auth/login` y `POST /auth/register` admiten cada uno hasta cinco
solicitudes por minuto y dirección IP, incluidos intentos inválidos. En Vercel
se utiliza `X-Real-IP`, proporcionada por su proxy; en desarrollo local se usa
la conexión directa, ignorando cabeceras enviadas por el cliente. Ante un fallo
de Redis, o si falta su configuración en Vercel o fuera de desarrollo, las
rutas devuelven `503` con `Retry-After: 30`, sin recurrir a memoria local.
En desarrollo sin Redis se usa memoria por proceso. El límite por IP puede
afectar a personas que comparten red y no reemplaza protección DDoS en el edge.
Configurar `REDIS_URL` en Vercel antes de desplegar; no compartir ni registrar
su valor. Conectividad a Upstash y cabeceras deben comprobarse en QA desplegado.

## Mascotas y códigos QR

`GET /pets` admite paginación y búsqueda; `GET /dashboard/user` devuelve el
resumen, las mascotas y los escaneos recientes. Los datos de mascotas pueden
tener campos opcionales, incluida la foto y el QR: una URL o relación nula no
significa que exista una imagen o medalla para mostrar.

El proyecto distingue QR `FISICO` (medalla) y `CLINICO` (estudios). El listado
administrativo `GET /qr` admite `page`, `limit`, `search`, `assignment` y
`tipo`. La activación vincula una medalla disponible con una mascota; el
reemplazo conserva los escaneos históricos y desactiva la medalla anterior.
Las veterinarias disponen de búsqueda y alta express para estudios.

**Configuración actual:** el generador de medallas en `app/utils/qr_generator.py`
construye una URL pública fija para `/scan/{codigo}` y no utiliza `FRONTEND_URL`
para esa URL. Verificar el destino antes de imprimir QR para otro entorno.

## Flujo público de escaneo y mapas

1. La página `/scan/{codigo}` consulta `GET /qr/check/{codigo}` y, para un QR
   asignado, llama a `POST /scans/process/{codigo}`. El backend crea el registro
   inicial y devuelve `scan_id`, mascota y datos de contacto.
2. El navegador solicita permiso de geolocalización. Si se concede, envía
   `{"latitud": -37.32, "longitud": -59.13}` mediante
   `PATCH /scans/{scan_id}/location`. Si no se concede, el escaneo inicial
   permanece sin coordenadas.
3. `PUT /scans/{scan_id}` permite completar datos como `mensaje_encontrador`
   y `telefono_encontrador`. Tras el commit, ambos endpoints encolan las tareas
   secundarias: geocodificación de coordenadas recibidas y notificación cuando
   hay mensaje o teléfono y correo del dueño.
4. El mapa del dueño consume los escaneos recientes de `/dashboard/user`,
   actualmente limitados a los últimos 30 días. El panel de escaneos de
   administración consulta `GET /scans`.

La geolocalización requiere permiso del visitante y un contexto seguro:
HTTPS o `localhost`. En una IP local servida por HTTP puede estar bloqueada.
El proceso de geocodificación y correo utiliza `BackgroundTasks` en memoria:
no garantiza entrega si el proceso se detiene, y los errores se registran en
los logs. `/s/{codigo}` redirige al flujo moderno cuando el segmento es el código.

**Advertencia de correo:** aunque el servicio pasa la dirección del dueño a la
función de envío, `app/core/mail.py` todavía fija el destinatario del mensaje.
Por lo tanto, no debe darse por verificada la entrega al dueño; revisar y
corregir este punto antes de usar notificaciones con datos reales.

## Veterinarias, estudios y conocimiento

Los dueños pueden vincular mascotas con veterinarias. La ficha veterinaria desde
el QR comprueba la relación existente; las historias clínicas se restringen al
profesional correspondiente. Los turnos permiten agenda semanal y cancelación,
y los recordatorios WhatsApp requieren credenciales, plantilla y consentimiento.

Los estudios se suben a almacenamiento R2/S3 cuando está configurado; sus
enlaces de acceso son temporales. El asistente utiliza documentos vectorizados:
las propuestas de turnos e historias deben confirmarse antes de guardar. Para
alcances, configuración y detalles, consultar el [README del backend](./README.md).

## Pruebas

Backend, desde `QR_PET_Backend`:

```powershell
python -m pytest
python -m pytest tests/test_scans.py -v
python -m pytest tests/test_auth_service.py tests/test_auth_rate_limit.py --cov=app.services.auth_service --cov-report=term-missing --cov-fail-under=80
```

Para cobertura, si está instalado `pytest-cov`, ejecutar
`pytest tests/ -v --cov=app`. Las pruebas unitarias de escaneo simulan BD y
servicios externos. La integración PostgreSQL de `tests/test_scans_postgres.py`
requiere `TEST_DATABASE_URL` y habilitación explícita mediante
`RUN_SCAN_QA_TESTS=1`; usa una transacción revertida. Usar exclusivamente una BD
QA autorizada y revisar las instrucciones del [README](./README.md).

Frontend, desde `frontend`:

```powershell
npm test
npx playwright install chromium
npm run e2e
npm run build
```

Playwright prueba usuario, administración y escaneo con API simulada en
desktop, tablet y móvil. No verifica la persistencia real ni la autorización
del servidor. La configuración arranca el frontend en el puerto 3107 y genera
un informe en `playwright-report/`.

## Operación y diagnóstico

- Confirmar migraciones y conexión a la BD del entorno correcto antes de iniciar.
- Si no aparece un marcador, verificar permiso GPS, respuesta del `PATCH`,
  coordenadas persistidas y el intervalo de consulta del mapa.
- Revisar logs del backend para fallos de geocodificación, correo y servicios
  externos. Un `200` al actualizar el escaneo no garantiza que una tarea
  posterior haya terminado correctamente.
- Evitar usar datos reales o credenciales en pruebas y documentación. Las
  pruebas de integración solo deben ejecutarse contra QA autorizada.
