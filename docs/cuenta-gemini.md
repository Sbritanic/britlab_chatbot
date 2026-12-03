# Cuenta de Gemini: plan gratuito para probar y cuenta paga para producción

## 1. Plan gratuito (para probar en local)

1. Entrá a <https://aistudio.google.com> con una cuenta de Google.
   Conviene una cuenta **del laboratorio** (no personal), así después la misma cuenta pasa a ser la paga.
2. Menú **Get API key** → **Create API key**. Google crea un proyecto de Google Cloud asociado.
3. Copiá la clave en `.env`:
   ```
   GOOGLE_API_KEY=AIza...
   ```
4. `make up` y después `make modelos` para ver qué modelos tenés disponibles.
   Elegí uno y fijalo en `.env` (por ejemplo `LLM_MODELO=google:gemini-3.8-flash`), luego `make up` de nuevo.
5. Probá en <http://localhost:8090> y corré `make eval`.

**Limitaciones del plan gratuito**
- Tiene un límite bajo de pedidos por minuto y por día. Si se supera, el bot responde
  "Tuve un problema…" y en `chatbot.mensaje.error_detalle` aparece el error 429.
- **En el plan gratuito Google puede usar los textos para mejorar sus productos** (y pueden ser
  revisados por personas). Usalo solo con preguntas de prueba, **nunca con pacientes reales**.

## 2. Cuenta paga (pago por uso)

Hay dos caminos. Los dos usan el mismo código: solo cambia el `.env`.

### Opción A — Activar facturación en AI Studio (la más rápida)

1. En AI Studio, en la página de API keys, elegí el proyecto y **Set up billing** / **Upgrade**.
2. Se crea o vincula una **cuenta de facturación** de Google Cloud (ver pasos 3 y 4 de la opción B).
3. La misma `GOOGLE_API_KEY` pasa al plan pago: más cuota, y los datos dejan de usarse para mejorar productos.

Sirve para un piloto. Para producción con datos de pacientes recomiendo la opción B.

### Opción B — Vertex AI (recomendada para producción)

Vertex AI es la versión empresarial: contrato de Google Cloud, elección de región,
cuentas de servicio en lugar de API keys y gestión de datos más clara para Legales.

1. **Cuenta dedicada.** Crear una cuenta de Google del laboratorio (idealmente Google Workspace con
   el dominio del laboratorio, por ejemplo `ia@dominio`) con verificación en dos pasos.
   Sumar como administrador a una segunda persona para no depender de una sola.
2. **Proyecto.** <https://console.cloud.google.com> → selector de proyectos → **Nuevo proyecto**
   (por ejemplo `britlab-chatbot`).
3. **Cuenta de facturación.** Menú **Facturación** → **Crear cuenta de facturación**:
   - País: Argentina. Tipo de cuenta: **Empresa**, con razón social y CUIT del laboratorio.
   - Medio de pago: tarjeta corporativa.
   - Las cuentas nuevas suelen recibir créditos de prueba; revisá la oferta vigente al crearla.
4. **Vincular** la cuenta de facturación al proyecto (Facturación → Administrar proyectos).
5. **Habilitar la API**: *APIs y servicios* → *Biblioteca* → **Vertex AI API** → Habilitar.
6. **Cuenta de servicio** para el servidor on-premise:
   *IAM y administración* → *Cuentas de servicio* → Crear `chatbot-onprem` con el rol
   **Usuario de Vertex AI** (`roles/aiplatform.user`) → *Claves* → *Agregar clave* → JSON.
   Guardar el archivo en el servidor fuera del repositorio (por ejemplo `secrets/gcp.json`, permisos 600).
7. **Configurar `.env`:**
   ```
   GOOGLE_API_KEY=
   LLM_MODELO=google-cloud:gemini-3.8-flash
   EMBEDDING_MODELO=google-cloud:gemini-embedding-001
   GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/gcp.json
   GOOGLE_CLOUD_PROJECT=britlab-chatbot
   GOOGLE_CLOUD_LOCATION=global
   ```
   y montar el archivo en los contenedores (ver `docs/produccion.md`).
   Con Vertex el bot agrega la etiqueta `app=chatbot-britlab` a cada llamada, visible en los reportes de facturación.

## 3. Controlar el gasto (hacerlo el primer día)

- **Presupuesto con alertas:** *Facturación* → *Presupuestos y alertas* → Crear, por ejemplo
  USD 20 por mes con avisos por mail al 50 %, 90 % y 100 %.
  Ojo: el presupuesto **avisa pero no corta** el servicio.
- **Tope real:** *IAM y administración* → *Cuotas* → limitar pedidos por minuto de la API.
  El bot además limita mensajes por IP (`RATE_LIMIT_MENSAJES`) y llamadas por mensaje.
- **Ver en qué se gastó:**
  - Lo facturado: *Facturación* → *Informes* (por día, servicio y SKU: tokens de entrada, salida, embeddings).
  - El detalle propio: `make metricas` (costo estimado por día) y la vista `chatbot.v_costo_por_intencion`.

## 4. Antes de usar datos reales

- Revisar con Legales los términos de Google Cloud y el anexo de procesamiento de datos (DPA),
  y la transferencia internacional de datos (Ley 25.326).
- Los cargos son en USD a la tarjeta: consultar con el contador el tratamiento impositivo.
