# Chatbot BritLab — MVP

Asistente web que responde **solo** sobre estudios y su preparación, preguntas frecuentes,
sedes y horarios, usando la información que cargan los empleados en el panel.

## Arranque rápido (local)

```bash
cp .env.example .env        # completar GOOGLE_API_KEY (ver docs/cuenta-gemini.md)
make up                     # construye y levanta todo; carga britlab.sql en un Postgres de prueba
```

- Chat de prueba: <http://localhost:8090>
- API (documentación): <http://localhost:8090/api/docs>
- Postgres de prueba: `localhost:5435` (usuario `postgres`, contraseña de `.env`)

Sin `GOOGLE_API_KEY` todo arranca igual: la búsqueda funciona por texto y el bot responde
un mensaje de error controlado en lugar de contestar.

## Comandos

| Comando | Qué hace |
|---|---|
| `make up` / `make down` | Levanta / detiene |
| `make logs` | Logs de api y worker |
| `make test` | Tests unitarios (LLM simulado, sin red) |
| `make eval` | Evalúa el bot real contra `backend/evals/golden.yaml` |
| `make modelos` | Modelos de Gemini disponibles para tu API key |
| `make metricas` | Mensajes, resultados, feedback y costo por día |
| `make sin-respuesta` | Preguntas que el bot no supo responder (insumo para FAQs) |
| `make psql` | Consola SQL |
| `make reset-db` | Recarga la base local desde `britlab.sql` |

## Arquitectura

```
Sitio web ──▶ nginx ──▶ api (FastAPI + Pydantic AI) ──▶ Postgres: vistas chatbot.v_* ──▶ public.* (panel)
 (widget) ◀─SSE─┘         │  guardrails · agente · grounding     └─ chatbot.* (índice, mensajes, feedback)
                          ├──▶ redis (caché, historial, rate limit, cola)
                          └──▶ Gemini (respuesta + embeddings)
                worker (Arq) ◀── LISTEN/NOTIFY de Postgres: reindexa al cambiar estudios/FAQs
```

Contenedores permanentes: `nginx`, `api`, `worker`, `redis` (~250 MB de RAM en total).
`migrate` corre una vez y termina; `db` existe solo en local.

### Flujo de un mensaje

1. **Datos personales** (DNI, CUIL, teléfono, mail, tarjeta, nombre) se enmascaran localmente
   antes de enviar nada a Gemini y antes de guardar (`app/pii.py`).
2. **Guardrails sin LLM**: urgencias médicas o de salud mental y prompt injection
   reciben una respuesta fija (`app/seguridad.py`).
3. **Caché** de respuestas para preguntas repetidas; se invalida sola cuando cambia el contenido.
4. **Agente** (`app/agente.py`): Gemini decide qué herramienta usar
   (`buscar_estudio`, `buscar_pregunta_frecuente`, `consultar_sedes_y_horarios`) y devuelve una
   salida estructurada. Un validador rechaza respuestas que citen datos no devueltos por las herramientas.
5. **Composición** (`app/respuesta.py`): la preparación de cada estudio se copia **textual** de la base;
   el modelo solo escribe la introducción. Si no hay datos, deriva al teléfono.
6. **Registro** en `chatbot.mensaje`: resultado, fuentes, tokens, costo y latencia.

### Qué lee de la base

Solo a través de vistas del schema `chatbot` (el rol `chatbot_app` no tiene acceso a `public`):

- Estudios propios (colega BRITLAB) con `habilitar_ia` y estado `activo`: nombre, alias, nemónico,
  muestra, indicaciones para pacientes y demora. **No** expone indicaciones para colegas ni datos internos.
- FAQs con `disponible_ia` y estado `activo`.
- Sedes, horarios y feriados (tablas nuevas, ver `db/propuesta_public.sql`).

Obras sociales y tarifarios quedan fuera del alcance.

## Datos de ejemplo (solo local)

`db/init/30_datos_demo.sql` agrega una sede, horarios, dos feriados, alias (PSA, ASO, AFP)
y dos FAQs marcadas como **EJEMPLO**, porque la base real todavía no tiene sedes
ni FAQs habilitadas para la IA. No aplicar en producción.

## Documentación

- [docs/cuenta-gemini.md](docs/cuenta-gemini.md) — API key gratuita y cuenta paga
- [docs/produccion.md](docs/produccion.md) — pasos y checklist para el servidor on-premise
