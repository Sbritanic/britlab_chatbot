"""API HTTP del chatbot."""
import hashlib
import json
import logging
import time
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from .chat import CLAVE_VERSION_CONTENIDO, ServicioChat
from .config import get_config
from .db import crear_pool
from .embeddings import Embeddings
from .repositorio import Repositorio

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("chatbot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = get_config()
    pool = await crear_pool(config.database_url)
    redis = aioredis.from_url(config.redis_url, decode_responses=True)
    embeddings = Embeddings(config, redis) if config.embeddings_habilitados else None
    if embeddings is None:
        log.warning("Sin GOOGLE_API_KEY: la búsqueda funciona sin embeddings y el agente no podrá responder.")
    repo = Repositorio(pool, umbral_trigrama=config.umbral_trigrama, umbral_vector=config.umbral_vector,
                       max_resultados=config.max_resultados)
    app.state.config = config
    app.state.redis = redis
    app.state.repo = repo
    app.state.chat = ServicioChat(config, repo, redis, embeddings)
    yield
    await pool.close()
    await redis.aclose()


app = FastAPI(title="Chatbot BritLab", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=get_config().lista_cors, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])


class EntradaChat(BaseModel):
    mensaje: str = Field(min_length=1, max_length=4000)
    conversacion_id: UUID | None = None


class EntradaFeedback(BaseModel):
    mensaje_id: int
    util: bool
    comentario: str | None = Field(default=None, max_length=1000)


# Lo fija el nginx que proxea (nunca el navegador): el nginx público siempre manda "web" y el
# del backoffice manda "backoffice" solo después de validar la sesión del panel (auth_request).
# La API no publica puertos, así que no se puede llegar a ella salteando un nginx.
HEADER_ORIGEN = "x-chatbot-origen"


def _origen(request: Request) -> str:
    return "backoffice" if request.headers.get(HEADER_ORIGEN) == "backoffice" else "web"


def _ip_hash(request: Request) -> str:
    ip = request.client.host if request.client else "desconocida"
    return hashlib.sha256((get_config().ip_hash_salt + ip).encode()).hexdigest()[:24]


async def _controlar_rate_limit(request: Request, ip_hash: str) -> None:
    config = request.app.state.config
    ventana = int(time.time() // config.rate_limit_ventana_seg)
    clave = f"rl:{ip_hash}:{ventana}"
    cantidad = await request.app.state.redis.incr(clave)
    if cantidad == 1:
        await request.app.state.redis.expire(clave, config.rate_limit_ventana_seg)
    if cantidad > config.rate_limit_mensajes:
        raise HTTPException(429, "Demasiados mensajes. Esperá unos minutos y probá de nuevo.")


@app.post("/api/chat")
async def chat(entrada: EntradaChat, request: Request):
    """Responde por Server-Sent Events: eventos `conversacion`, `estado` (0..n) y `respuesta`."""
    ip_hash = _ip_hash(request)
    origen = _origen(request)
    if origen == "web":   # el backoffice ya exige login; todo el personal sale por la misma IP del proxy
        await _controlar_rate_limit(request, ip_hash)
    conversacion_id = entrada.conversacion_id or uuid4()
    servicio: ServicioChat = request.app.state.chat

    async def eventos():
        yield {"event": "conversacion", "data": json.dumps({"conversacion_id": str(conversacion_id)})}
        async for evento in servicio.responder(entrada.mensaje, conversacion_id, ip_hash, origen):
            tipo = evento.pop("evento")
            yield {"event": tipo, "data": json.dumps(evento, ensure_ascii=False)}

    return EventSourceResponse(eventos(), ping=15)


@app.post("/api/feedback", status_code=204)
async def feedback(entrada: EntradaFeedback, request: Request):
    if not await request.app.state.repo.guardar_feedback(entrada.mensaje_id, entrada.util, entrada.comentario):
        raise HTTPException(404, "Mensaje inexistente")


@app.get("/api/health")
async def health(request: Request):
    await request.app.state.repo.pool.fetchval("SELECT 1")
    await request.app.state.redis.ping()
    return {"estado": "ok"}


@app.get("/api/interno/estado")
async def estado(request: Request):
    """Configuración y salud del chatbot, para el dashboard del backoffice.

    El nginx público no expone /api/interno/ (ver widget/nginx.conf).
    """
    config = request.app.state.config
    redis = request.app.state.redis
    return {
        "estado": "ok",
        "modelo": config.llm_modelo,
        "modelos_respaldo": config.modelos_respaldo,
        "embeddings": config.embedding_modelo if config.embeddings_habilitados else None,
        "version_contenido": await redis.get(CLAVE_VERSION_CONTENIDO),
        "rate_limit": {"mensajes": config.rate_limit_mensajes, "ventana_seg": config.rate_limit_ventana_seg},
    }
