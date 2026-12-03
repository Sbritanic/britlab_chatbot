"""Orquestación de un mensaje: guardrails → caché → agente → composición → registro."""
import asyncio
import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator
from uuid import UUID

from pydantic_ai import ModelAPIError, ModelRequest, ModelResponse, TextPart, UsageLimits, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel

from .agente import INSTRUCCIONES, Deps, agente
from .config import Config
from .embeddings import Embeddings
from .pii import anonimizar
from .repositorio import Repositorio
from .respuesta import Mensajes, RespuestaFinal, componer
from .seguridad import es_inyeccion, tipo_urgencia
from .texto import normalizar

log = logging.getLogger(__name__)

CLAVE_VERSION_CONTENIDO = "chatbot:version_contenido"
TIMEOUT_AGENTE_SEG = 60   # total del mensaje; cada llamada al modelo tiene su propio timeout (LLM_TIMEOUT_SEG)


def _pasar_al_respaldo(exc: Exception) -> bool:
    """Errores de la API (503, 429, 404) y también timeouts: Google a veces tarda 30-45 s sin dar error."""
    return isinstance(exc, (ModelAPIError, TimeoutError)) or any(
        c.__name__ == "TimeoutException" for c in type(exc).__mro__)


def _describir_error(exc: BaseException) -> str:
    """Si fallaron todos los modelos (FallbackModel), detalla el motivo de cada uno."""
    if isinstance(exc, BaseExceptionGroup):
        partes = [f"{type(e).__name__}: {str(e)[:300]}" for e in exc.exceptions]
        return f"{type(exc).__name__}: " + " | ".join(partes)
    return f"{type(exc).__name__}: {exc}"[:2000]


class ServicioChat:
    def __init__(self, config: Config, repo: Repositorio, redis, embeddings: Embeddings | None,
                 modelo: Model | str | None = None):
        self.config = config
        self.repo = repo
        self.redis = redis
        self.embeddings = embeddings
        if modelo is None and config.modelos_respaldo:
            modelo = FallbackModel(config.llm_modelo, *config.modelos_respaldo, fallback_on=_pasar_al_respaldo)
        self.modelo = modelo or config.llm_modelo
        self.mensajes = Mensajes(config.contacto_telefono, config.contacto_whatsapp)

    async def responder(self, texto: str, conversacion_id: UUID, ip_hash: str,
                        origen: str = "web") -> AsyncIterator[dict]:
        """Genera eventos: {'evento': 'estado'|'respuesta', ...}.

        origen="backoffice": pruebas del personal desde el panel. Se guardan igual (con su
        origen) pero no se registran como pendientes, para no mezclarlas con pacientes.
        """
        inicio = time.perf_counter()
        texto = texto.strip()
        await self.repo.asegurar_conversacion(conversacion_id, ip_hash, origen)

        pii = anonimizar(texto)
        pregunta = pii.texto
        registro = dict(conversacion_id=conversacion_id, pregunta_anonimizada=pregunta,
                        pii_detectada=pii.entidades)

        # 1. Guardrails sin LLM -------------------------------------------------
        fija = self._respuesta_fija(pregunta)
        if fija is not None:
            yield await self._finalizar(fija, registro, inicio)
            return

        # 2. Caché (solo para la primera pregunta de una conversación) ---------
        historial = await self._leer_historial(conversacion_id)
        clave_cache = await self._clave_cache(pregunta) if not historial else None
        if clave_cache and (guardada := await self.redis.get(clave_cache)):
            final = RespuestaFinal(**json.loads(guardada))
            yield await self._finalizar(final, registro, inicio, desde_cache=True)
            await self._guardar_historial(conversacion_id, historial, pregunta, final.texto)
            return

        # 3. Agente ---------------------------------------------------------------
        estados: asyncio.Queue = asyncio.Queue()
        deps = Deps(repo=self.repo, embeddings=self.embeddings, zona_horaria=self.config.zona_horaria,
                    telefono=self.config.contacto_telefono, estados=estados)
        tarea = asyncio.create_task(asyncio.wait_for(agente.run(
            pregunta,
            model=self.modelo,
            deps=deps,
            message_history=self._historial_a_mensajes(historial),
            model_settings=self._model_settings(),
            # Varios estudios = una búsqueda por estudio + respuesta + algún reintento del validador.
            usage_limits=UsageLimits(request_limit=8, tool_calls_limit=10),
        ), timeout=TIMEOUT_AGENTE_SEG))
        try:
            while not tarea.done():
                try:
                    yield {"evento": "estado", "texto": await asyncio.wait_for(estados.get(), timeout=0.25)}
                except TimeoutError:
                    pass
            resultado = tarea.result()
        except Exception as exc:
            log.exception("Error al ejecutar el agente")
            final = RespuestaFinal(self.mensajes.error, "error", None)
            yield await self._finalizar(final, registro, inicio, error=_describir_error(exc))
            return
        finally:
            if not tarea.done():
                tarea.cancel()

        # 4. Composición y registro ----------------------------------------------
        final = await componer(resultado.output, self.repo, self.mensajes)
        uso = resultado.usage
        yield await self._finalizar(
            final, registro, inicio,
            modelo=resultado.response.model_name,   # el que respondió de verdad (principal o respaldo)
            tokens_entrada=uso.input_tokens, tokens_salida=uso.output_tokens,
            costo_usd=float(uso.cost) if uso.cost is not None else None,
        )
        if final.resultado in ("sin_informacion", "fuera_de_alcance") and origen == "web":
            await self.repo.registrar_sin_respuesta(pregunta, final.resultado)
        if clave_cache and final.resultado in ("respondida", "fuera_de_alcance"):
            await self.redis.set(clave_cache, json.dumps(final.__dict__), ex=self.config.cache_ttl_seg)
        await self._guardar_historial(conversacion_id, historial, pregunta, final.texto)

    # ------------------------------------------------------------------ helpers
    def _respuesta_fija(self, pregunta: str) -> RespuestaFinal | None:
        if len(pregunta) > self.config.max_largo_mensaje:
            return RespuestaFinal(self.mensajes.demasiado_largo(self.config.max_largo_mensaje), "bloqueada", None)
        if urgencia := tipo_urgencia(pregunta):
            texto = (self.mensajes.urgencia_salud_mental if urgencia == "salud_mental"
                     else self.mensajes.urgencia_medica)
            return RespuestaFinal(texto, "urgencia", "urgencia")
        if es_inyeccion(pregunta):
            return RespuestaFinal(self.mensajes.bloqueada, "bloqueada", None)
        return None

    async def _finalizar(self, final: RespuestaFinal, registro: dict, inicio: float, **extra) -> dict:
        mensaje_id = await self.repo.guardar_mensaje(
            **registro, respuesta=final.texto, intencion=final.intencion, resultado=final.resultado,
            fuentes=final.fuentes, latencia_ms=int((time.perf_counter() - inicio) * 1000),
            desde_cache=extra.pop("desde_cache", False), error_detalle=extra.pop("error", None), **extra)
        return {"evento": "respuesta", "mensaje_id": mensaje_id, "texto": final.texto,
                "resultado": final.resultado, "fuentes": final.fuentes}

    def _model_settings(self) -> dict:
        ajustes: dict = {
            "max_tokens": 1024,
            "thinking": "low" if self.config.llm_thinking else False,
            "timeout": self.config.llm_timeout_seg,   # por llamada; al vencer pasa al modelo de respaldo
        }
        if self.config.llm_modelo.startswith("google-cloud:"):
            # Etiquetas visibles en la facturación de Google Cloud (solo Vertex AI).
            ajustes["google_labels"] = {"app": "chatbot-britlab"}
        return ajustes

    async def _clave_cache(self, pregunta: str) -> str:
        # Se invalida sola si cambia el contenido (worker), el modelo o las instrucciones (deploy).
        version = await self.redis.get(CLAVE_VERSION_CONTENIDO) or "0"
        config = f"{self.config.llm_modelo}|{self.config.llm_modelo_respaldo}|{self.config.llm_thinking}"
        huella = hashlib.sha256((config + INSTRUCCIONES).encode()).hexdigest()[:12]
        digest = hashlib.sha256(normalizar(pregunta).encode()).hexdigest()
        return f"resp:{version}:{huella}:{digest}"

    async def _leer_historial(self, conversacion_id: UUID) -> list[list[str]]:
        guardado = await self.redis.get(f"hist:{conversacion_id}")
        return json.loads(guardado) if guardado else []

    async def _guardar_historial(self, conversacion_id: UUID, historial: list, pregunta: str, respuesta: str):
        historial = (historial + [[pregunta, respuesta]])[-self.config.historial_turnos:]
        await self.redis.set(f"hist:{conversacion_id}", json.dumps(historial), ex=self.config.historial_ttl_seg)

    @staticmethod
    def _historial_a_mensajes(historial: list[list[str]]) -> list:
        mensajes = []
        for pregunta, respuesta in historial:
            mensajes.append(ModelRequest(parts=[UserPromptPart(pregunta)]))
            mensajes.append(ModelResponse(parts=[TextPart(respuesta)]))
        return mensajes
