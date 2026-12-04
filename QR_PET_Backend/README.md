# QR Pet Backend

## Ubicación de escaneos

Al actualizar un escaneo, `PATCH /api/v1/scans/{id}/location` guarda las
coordenadas y `PUT /api/v1/scans/{id}` actualiza los datos del encontrador.
Después de confirmar los cambios, se ejecutan en segundo plano la
geocodificación de las coordenadas recibidas y, si hay mensaje o teléfono,
la notificación al correo del dueño. Estas tareas se ejecutan en el proceso
del servidor y pueden perderse si se detiene antes de completarlas.

## Pruebas de escaneos

Desde el directorio del backend, ejecutá `python -m pytest tests/test_scans.py`.
Estas pruebas simulan la base de datos y los servicios secundarios.

La integración PostgreSQL usa una base de QA existente con las migraciones
aplicadas. Configurá `TEST_DATABASE_URL` con una URL `postgresql+asyncpg` de
QA, nunca de producción. Solo con autorización explícita, ejecutá:

```powershell
$env:RUN_SCAN_QA_TESTS = "1"
python -m pytest tests/test_scans_postgres.py
Remove-Item Env:RUN_SCAN_QA_TESTS
```

La prueba usa datos ficticios en una transacción revertida, verifica que no
queden registros y no ejecuta geocodificación ni envía correos. Sin la variable
de autorización, se omite. La base configurada para la aplicación puede ser la
misma que QA: comprobalo antes de ejecutar la integración.

## Listados de códigos QR

La lista administrativa `GET /api/v1/qr` admite `page`, `limit`, `search` y `assignment`.
La búsqueda contempla código, lote, nombre de mascota, nombre y correo del dueño; `assignment`
puede ser `all`, `assigned` o `available`. El panel consume el total y permite cambiar de página.
El listado de mascotas del usuario `GET /api/v1/pets` también admite `search`, además de `page`
y `limit`, buscando por nombre, especie, raza o código QR.

## Reemplazo de medalla QR

Desde la ficha de una mascota, el dueño puede vincular una medalla disponible o reemplazar la
actual con `POST /api/v1/pets/{pet_id}/qr`, enviando `{"codigo":"..."}`. La operación comprueba
que la mascota pertenezca al usuario autenticado y que el nuevo QR exista, esté activo y no se
haya asignado previamente. En una única transacción se desactiva la medalla anterior y se vincula
la nueva; no se crea otra mascota ni se modifican sus turnos, historias clínicas o clínica
asociada. El QR anterior queda inactivo para conservar los escaneos históricos, pero ya no abre
la ficha pública ni aparece como medalla activa.

## Ficha clínica desde el escaneo

Al escanear un QR vinculado, una veterinaria autenticada puede abrir la ficha clínica solo si la
mascota tiene un vínculo explícito con esa clínica, un turno o una historia clínica previa. Para
habilitar el acceso inicial antes del primer turno, el dueño debe vincular la mascota con la
veterinaria. La ruta autenticada de escaneo no registra una ubicación de encontrador ni devuelve
datos del dueño. La ficha pagina únicamente las historias creadas por la veterinaria actual y
permite registrar consultas y editar sus propios registros. Para otros roles se mantiene la
experiencia pública de contacto y reporte.

## Turnos y recordatorios por WhatsApp

Los turnos se muestran en una agenda semanal. El endpoint `GET /api/v1/turnos/agenda/semanal`
recibe `inicio` y `fin` como datetimes ISO 8601 con zona horaria (intervalo de siete días).
Eliminar un turno lo marca como `CANCELADO`; el registro se conserva y deja de aparecer en la
agenda.

Para activar recordatorios automáticos:

1. Aplicá las migraciones con `alembic upgrade head`. Los clientes existentes quedan con el
   consentimiento de WhatsApp desactivado.
2. Configurá `WHATSAPP_ACCESS_TOKEN` y `WHATSAPP_PHONE_NUMBER_ID` de WhatsApp Cloud API.
   Opcionalmente, configurá `WHATSAPP_TEMPLATE_NAME`, `WHATSAPP_TEMPLATE_LANGUAGE`,
   `WHATSAPP_API_VERSION` y `REMINDER_TIMEZONE`.
3. Creá y aprobá en Meta una plantilla de mensaje con cinco variables de texto en el cuerpo,
   en este orden: nombre del cliente, nombre de la mascota, fecha, hora y tipo de servicio.
4. El cliente debe cargar su teléfono internacional y aceptar el consentimiento en “Modificar
   contacto” en el dashboard. El permiso puede revocarse desde allí.
5. Reiniciá el backend. El scheduler consulta cada cinco minutos y envía la plantilla en la
   ventana de las 24 horas previas al turno, con diez minutos de margen para absorber demoras
   del proceso. Solo procesa turnos programados; al confirmar el envío, los marca para no
   repetirlo.

Sin las dos variables obligatorias de WhatsApp, el scheduler informa que queda desactivado y
no intenta enviar mensajes. Los fallos de envío quedan registrados y el turno no se marca como
notificado, de modo que pueda reintentarse en la siguiente ejecución.

## Alta de clientes por veterinarios

El veterinario puede crear una cuenta cliente desde la pestaña **Clientes**. La cuenta queda
vinculada a su perfil aunque todavía no tenga mascotas. Se genera un token de activación único
con vencimiento a las 48 horas y se envía una plantilla de WhatsApp llamada
`WHATSAPP_ACTIVATION_TEMPLATE_NAME` (por defecto `activacion_cuenta`), con dos variables en el
cuerpo: nombre del cliente y enlace de activación. El cliente define su contraseña privada en
el enlace; no se envía ni se comparte una contraseña temporal.

Si WhatsApp no está configurado o Meta rechaza el envío, la cuenta sigue creada y el veterinario
recibe el enlace de activación para compartirlo manualmente. El enlace solo se guarda en forma
de hash en la base de datos. Se pueden configurar `WHATSAPP_ACTIVATION_TEMPLATE_NAME` y
`WHATSAPP_TEMPLATE_LANGUAGE` junto con las credenciales de WhatsApp Cloud API.

El veterinario puede cargar un logo PNG/JPG/WebP de hasta 2 MB desde su panel. Se normaliza a
WebP y se muestra a todos los clientes asociados a la veterinaria en su dashboard. Clientes
asociados a varias veterinarias verán todas sus marcas. Las vinculaciones existentes por turnos
e historias clínicas se migran automáticamente.

Los clientes pendientes de activación pueden recibir un nuevo enlace desde la lista de clientes.
Si Meta rechaza el envío de WhatsApp, el panel muestra el motivo devuelto por la API y permite
copiar el enlace para enviarlo manualmente. Las páginas bajo `/auth` no llevan prefijo de idioma;
el enlace directo a `/auth/activate` funciona con el middleware de `next-intl`.

## Asistente y conocimiento vectorizado

Aplicá `alembic upgrade head` para agregar alcance a `knowledge_vectors` y el indicador
`historias_clinicas.vectorizada`. Las filas de conocimiento existentes se consideran documentos
globales del administrador.

En **Dashboard Admin → Conocimiento IA**, administración puede cargar PDF, Word `.docx` o TXT
(máximo 10 MB; texto extraído hasta 300.000 caracteres). Los archivos se dividen en fragmentos,
se vectorizan con Gemini y quedan disponibles para usuarios y veterinarios. Solo administración
puede cargar documentos; la API rechaza las cargas de otros roles aunque se invoquen directamente.
En la pestaña **Conocimiento IA** del panel veterinario, el profesional puede consultar los
documentos compartidos por administración y vectorizar sus historias clínicas pendientes.

El asistente aparece en los paneles de administración, usuario y veterinario. Las respuestas de usuario consultan el conocimiento global del administrador y los documentos
generales de las veterinarias vinculadas a sus mascotas; nunca recuperan historias clínicas. Las
respuestas veterinarias combinan ese contenido compartido con documentos del veterinario
autenticado, mascotas de sus clientes vinculados e historias clínicas creadas por ese veterinario;
el vínculo con una mascota no habilita a leer historias de otras clínicas. El mismo alcance se
aplica al historial, al dashboard y a la exportación clínica. El backend filtra esos alcances antes
de recuperar contexto. Las nuevas historias se vectorizan al registrarse. `POST
/api/v1/historias-clinicas/vectorizar` permite reintentar historias propias que quedaron pendientes,
con un máximo de 200 por llamada.

El chatbot veterinario también puede consultar la agenda en modo de solo lectura. Los filtros
por fecha, mascota y estado se interpretan como datos estructurados y se consultan directamente
en PostgreSQL, limitando siempre los resultados al veterinario autenticado. Los turnos no se
vectorizan; los resúmenes agregan los estados en la base de datos y las listas se limitan a 50
resultados por consulta (se informa si hay más resultados).

El chat veterinario también puede proponer turnos y altas o modificaciones de historias clínicas.
`POST /api/v1/conocimiento/acciones/proponer` interpreta la solicitud, pero no escribe datos;
el profesional revisa la propuesta y confirma explícitamente mediante
`POST /api/v1/conocimiento/acciones/confirmar`. Para modificar una historia se identifica primero
un registro propio del veterinario y se pide confirmación sobre ese registro. Las escrituras se
delegan a los servicios de turnos e historias clínicas, que vuelven a validar permisos y vínculo
con la mascota. El chat usa el dictado de voz del navegador: el servidor recibe la transcripción,
no un archivo de audio. La edición de historias también está disponible mediante
`PATCH /api/v1/historias-clinicas/{historia_id}`.

Las rutas de carga, listado y consulta de conocimiento requieren autenticación. Solo administración
puede cargar documentos; el alcance se determina por el rol autenticado y nunca por un identificador
de propietario enviado por el cliente. La vectorización de historias clínicas continúa restringida
al veterinario autenticado y a sus propios registros.
