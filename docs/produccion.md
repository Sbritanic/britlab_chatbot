# Pasar a producción (misma base que el panel)

En producción **no** se usa el contenedor `db` de este proyecto: el chatbot usa la base del
panel (`postgres_prod`, base `lab_db_prod`), que es la misma donde los operadores cargan
estudios y FAQs. Solo lo consume el backoffice (Web BritLab > Chatbot): no se levanta el
widget público ni se abre ningún puerto.

```
Navegador ──▶ :8088 frontend_prod (nginx del panel)
                 ├─ /api/...          ──▶ backend_prod (Flask) ──▶ postgres_prod
                 └─ /chatbot-api/...  ──▶ chatbot-api:8000 ──────▶ postgres_prod (schema chatbot)
                                          worker / redis
            (todo por la red Docker "britlab_chatbot")
```

## 0. Backup (antes de tocar nada)

```bash
docker exec postgres_prod pg_dump -U flask_user -Fc lab_db_prod > ~/backup_antes_chatbot.dump
```

## 1. Panel: Postgres con pgvector y red compartida

En el repo del backoffice (`flask-lab-api/`), `docker-compose_prod.yml` ya trae:

- `db` construido desde `db/Dockerfile`: `postgres:15-alpine` + pgvector. Es la misma imagen
  base, así que usa el volumen de datos existente sin migrar nada.
- `db`, `web` y `frontend` en la red `britlab_chatbot`.
- `web` sin `CHATBOT_DATABASE_URL` (el schema `chatbot` está en la misma base).

```bash
docker network inspect britlab_chatbot >/dev/null 2>&1 || docker network create britlab_chatbot
cd <backoffice>/flask-lab-api && git pull
docker compose -f docker-compose_prod.yml up -d --build
```

## 2. Base: tablas de sedes y rol del chatbot (una sola vez)

```bash
cd <backoffice>
# Tablas sede / sede_horario / sede_excepcion / estudio_alias (si no se aplicó antes)
docker exec -i postgres_prod psql -U flask_user -d lab_db_prod < database/migracion_sedes_chatbot.sql

# Rol con el que corre el chatbot: solo ve el schema "chatbot"
docker exec -it postgres_prod psql -U flask_user -d lab_db_prod \
  -c "CREATE ROLE chatbot_app LOGIN PASSWORD '<contraseña-larga>';"
```

Las extensiones (`vector`, `pg_trgm`, `unaccent`), el schema `chatbot`, las vistas, los triggers y
los permisos los crea `migrate` al levantar el chatbot, con el usuario `flask_user`.

## 3. Chatbot

```bash
cd <britlab_chatbot>
cp .env.example .env
```

En `.env` (nunca en el repositorio):

```
GOOGLE_API_KEY=<clave de un proyecto con facturación>
LLM_MODELO=google:<modelo fijo, no -latest>
DATABASE_URL=postgresql://chatbot_app:<contraseña-chatbot_app>@postgres_prod:5432/lab_db_prod
MIGRACION_DATABASE_URL=postgresql+psycopg://flask_user:<contraseña-flask_user>@postgres_prod:5432/lab_db_prod
IP_HASH_SALT=<openssl rand -hex 32>
CONTACTO_TELEFONO=<teléfono real>
```

`POSTGRES_PASSWORD`, `CHATBOT_DB_PASSWORD` y `CORS_ORIGINS` no se usan en este modo.

```bash
make up-produccion        # levanta redis, migrate (una vez), api y worker
docker compose ps
docker compose logs migrate   # tiene que terminar sin errores
docker exec frontend_prod wget -qO- http://chatbot-api:8000/api/health   # {"estado":"ok"}
```

Después: panel > Web BritLab > Chatbot.

Para Vertex AI (`LLM_MODELO=google-cloud:...`), montar la clave de la cuenta de servicio con un
`docker-compose.override.yml`:

```yaml
services:
  migrate: { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
  api:     { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
  worker:  { volumes: ["./secrets/gcp.json:/run/secrets/gcp.json:ro"] }
```

## 4. Actualizar

```bash
cd <britlab_chatbot> && git pull && make up-produccion
```

## 5. Seguridad y permisos

- La API del chatbot no publica puertos: solo se llega por la red `britlab_chatbot`.
- `/chatbot-api/` en el nginx del panel valida la sesión contra Flask (`auth_request` a
  `/api/chatbot/sesion`, módulo **Web**) y marca la conversación como `origen=backoffice`.
- `chatbot_app` no tiene acceso a `public`: lee estudios, FAQs y sedes por las vistas `chatbot.v_*`.
- Ver el módulo requiere rol en **Web**. Marcar pendientes como revisados requiere Administrador
  en **Web** o **FAQ**; crear la FAQ desde un pendiente requiere Administrador en **FAQ**.

## 6. Checklist

- [ ] Backup tomado (paso 0).
- [ ] Sedes, horarios y feriados reales cargados.
- [ ] Estudios con `habilitar_ia` revisados: ninguno sin indicaciones si requiere preparación.
- [ ] FAQs redactadas para el paciente y con `disponible_ia`.
- [ ] Modelo fijo en `LLM_MODELO` y `make eval` al 100 %.
- [ ] Presupuesto y alertas configurados en Google Cloud.
- [ ] Backups del schema `chatbot` y política de retención de `chatbot.mensaje`.

## Anexo: widget en el sitio público (no se usa por ahora)

Requiere el perfil `publico` (`docker compose --profile publico up -d`), TLS delante del puerto
8090 y `CORS_ORIGINS` con el dominio real.

```html
<script src="https://<servidor-chatbot>/chatbot-widget.js" defer></script>
<britlab-chatbot api-url="https://<servidor-chatbot>/api"></britlab-chatbot>
```
