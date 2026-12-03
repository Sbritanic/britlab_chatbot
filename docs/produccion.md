# Pasar a producción (servidor on-premise + Postgres existente)

En producción no se usa el contenedor `db`: el chatbot se conecta al Postgres del panel.

## 1. Base de datos (lo hace el DBA, una sola vez)

```sql
-- Extensiones (requieren superusuario)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Rol con el que corre el chatbot: solo verá el schema "chatbot"
CREATE ROLE chatbot_app LOGIN PASSWORD '<contraseña-larga>';
```

- El servidor necesita **pgvector** instalado (paquete `postgresql-15-pgvector` o equivalente).
- Las tablas de `db/propuesta_public.sql` (sedes, horarios, feriados, alias) tienen que existir:
  idealmente las incorpora el equipo del panel a sus migraciones, junto con sus pantallas de carga.
- La migración del chatbot (`migrate`) corre con un usuario dueño de las tablas de `public`
  (por ejemplo `flask_user`), porque crea triggers sobre ellas. Ese usuario solo lo usa `migrate`.

## 2. Configuración

`.env` en el servidor (nunca en el repositorio):

```
DATABASE_URL=postgresql://chatbot_app:<contraseña>@<host-postgres>:5432/<base>
MIGRACION_DATABASE_URL=postgresql+psycopg://flask_user:<contraseña>@<host-postgres>:5432/<base>
CORS_ORIGINS=https://www.dominio-del-sitio
IP_HASH_SALT=<texto aleatorio largo>
CONTACTO_TELEFONO=<teléfono real>
LLM_MODELO=google-cloud:<modelo fijo>
```

Para Vertex AI, montar la clave de la cuenta de servicio con un `docker-compose.override.yml`:

```yaml
services:
  migrate: { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
  api:     { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
  worker:  { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
```

Levantar sin el perfil local (no se crea el contenedor `db`):

```
docker compose up -d --build
```

## 3. Checklist antes de abrir al público

- [ ] TLS en nginx (puerto 443 con certificado del dominio) y solo el 443 abierto hacia afuera.
- [ ] `CORS_ORIGINS` con el dominio real únicamente.
- [ ] Datos reales de sedes, horarios y feriados cargados (borrar los de ejemplo).
- [ ] Estudios con `habilitar_ia` revisados: ninguno sin indicaciones si requiere preparación.
- [ ] FAQs redactadas para el paciente y con `disponible_ia`.
- [ ] Modelo fijo en `LLM_MODELO` (no `-latest`) y `make eval` al 100 %.
- [ ] Presupuesto y alertas configurados en Google Cloud.
- [ ] Política de privacidad y aviso de asistente automático publicados (Legales).
- [ ] Backups del schema `chatbot` y política de retención de `chatbot.mensaje`.

## 4. Integrar el widget en el sitio (Vue)

```html
<script src="https://<servidor-chatbot>/chatbot-widget.js" defer></script>
<britlab-chatbot api-url="https://<servidor-chatbot>/api"></britlab-chatbot>
```

En Vue hay que indicarle que es un Web Component (en `vite.config`):

```js
vue({ template: { compilerOptions: { isCustomElement: (tag) => tag === 'britlab-chatbot' } } })
```

## 5. Módulo Chatbot del backoffice (Web BritLab > Chatbot)

El panel (`flask-lab-api`) muestra el dashboard, los pendientes y una ventana de prueba.
Corre en el mismo servidor y se comunica con el chatbot por una red Docker compartida:

```
docker network create britlab_chatbot          # una sola vez (en local lo hace `make up`)
```

- **Chatbot**: el servicio `api` ya está en esa red con el alias `chatbot-api` (ver `docker-compose.yml`).
- **Panel**: los servicios `web` (Flask) y `frontend` (nginx) tienen que estar en la red
  `britlab_chatbot` (`external: true`). En `docker-compose.yml` de desarrollo ya está; en
  `docker-compose_prod.yml` hay que agregar lo mismo.
- **Base**: en producción el schema `chatbot` vive en la misma base del panel, así que Flask no
  necesita `CHATBOT_DATABASE_URL`. La migración 0004 le da a `flask_user` lectura del schema y
  permiso para marcar pendientes como revisados.
- **Seguridad**: `/chatbot-api/` en el nginx del panel valida la sesión contra Flask
  (`auth_request` a `/api/chatbot/sesion`, módulo **Web**) y marca la conversación como
  `origen=backoffice`. Esas pruebas no suman a métricas ni a pendientes y no tienen rate limit.
  El nginx público siempre fuerza `origen=web` y no expone `/api/interno/`.
- **Permisos**: ver el módulo requiere rol en **Web**. Marcar pendientes como revisados requiere
  Administrador en **Web** o **FAQ**, y crear la FAQ desde un pendiente requiere Administrador en **FAQ**.

### Solo backoffice (sin widget público)

Si el chat no se publica en el sitio web, en el servidor se levanta con:

```
make up-backoffice
```

No crea el contenedor `nginx` ni abre el puerto 8090: el panel llega a la API por la red
`britlab_chatbot`. El Postgres del chatbot queda en `127.0.0.1:5435`, sin acceso desde afuera.
