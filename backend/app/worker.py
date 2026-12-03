"""Worker de reindexación (Arq + Redis).

- Escucha el canal `chatbot_reindex` de Postgres (LISTEN/NOTIFY) y encola una
  sincronización del tipo de contenido que cambió.
- Cada 10 minutos reconcilia todo, por si algún aviso se perdió (NOTIFY no se
  guarda si el worker estaba caído).
- Después de cada cambio incrementa la versión de contenido: invalida la caché de respuestas.
"""
import asyncio
import logging

import asyncpg
from arq import cron
from arq.connections import RedisSettings

from .chat import CLAVE_VERSION_CONTENIDO
from .config import get_config
from .db import crear_pool
from .embeddings import Embeddings
from .indexador import sincronizar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("worker")

CANAL = "chatbot_reindex"
TABLA_A_ORIGEN = {
    "estudio": "estudio", "estudio_colega": "estudio", "estudio_alias": "estudio", "muestra": "estudio",
    "faq": "faq",
    "sede": "sede", "sede_horario": "sede", "sede_excepcion": "sede",
}
ORIGENES_INDEXADOS = ("estudio", "faq")


async def sincronizar_origen(ctx, origen: str) -> int:
    """Job: sincroniza un origen. Repite si llegaron avisos nuevos mientras corría."""
    redis = ctx["redis"]
    total = 0
    while True:
        await redis.delete(f"sucio:{origen}")
        if origen in ORIGENES_INDEXADOS:
            total += await sincronizar(ctx["pool"], ctx["embeddings"], origen)
        else:
            total += 1   # sedes: no se indexan (se consultan por SQL), solo se invalida la caché
        if not await redis.exists(f"sucio:{origen}"):
            break
    if total:
        await redis.incr(CLAVE_VERSION_CONTENIDO)
    return total


async def reconciliar(ctx) -> None:
    cambios = 0
    for origen in ORIGENES_INDEXADOS:
        cambios += await sincronizar(ctx["pool"], ctx["embeddings"], origen)
    if cambios:
        await ctx["redis"].incr(CLAVE_VERSION_CONTENIDO)
        log.info("Reconciliación: %d cambios aplicados", cambios)


async def _encolar(redis, origen: str) -> None:
    await redis.set(f"sucio:{origen}", 1)
    # Mismo job_id: si ya hay una sincronización pendiente, no se duplica.
    await redis.enqueue_job("sincronizar_origen", origen, _job_id=f"sync:{origen}", _defer_by=2)


async def escuchar_postgres(ctx) -> None:
    """Mantiene una conexión con LISTEN; se reconecta si se corta."""
    config = get_config()
    while True:
        try:
            conn = await asyncpg.connect(config.database_url)

            def al_recibir(_conn, _pid, _canal, tabla: str):
                if origen := TABLA_A_ORIGEN.get(tabla):
                    asyncio.get_running_loop().create_task(_encolar(ctx["redis"], origen))

            await conn.add_listener(CANAL, al_recibir)
            log.info("Escuchando cambios en el canal '%s'", CANAL)
            # Al (re)conectar pudo haberse perdido algún aviso: reconciliar.
            for origen in ORIGENES_INDEXADOS:
                await _encolar(ctx["redis"], origen)
            while True:
                await asyncio.sleep(30)
                await conn.fetchval("SELECT 1")   # detecta conexiones caídas
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Conexión LISTEN perdida (%s). Reintentando en 5 s", exc)
            await asyncio.sleep(5)


async def al_iniciar(ctx) -> None:
    config = get_config()
    ctx["pool"] = await crear_pool(config.database_url, max_size=3)
    ctx["embeddings"] = Embeddings(config) if config.embeddings_habilitados else None
    if ctx["embeddings"] is None:
        log.warning("Sin GOOGLE_API_KEY: se indexa solo por texto (sin embeddings)")
    ctx["listener"] = asyncio.create_task(escuchar_postgres(ctx))


async def al_terminar(ctx) -> None:
    # Si al_iniciar falló (p. ej. no pudo conectarse a la base), estas claves no existen:
    # no hay que tapar el error original con un KeyError.
    if listener := ctx.get("listener"):
        listener.cancel()
    if pool := ctx.get("pool"):
        await pool.close()


class WorkerSettings:
    functions = [sincronizar_origen]
    cron_jobs = [cron(reconciliar, minute=set(range(0, 60, 10)))]
    on_startup = al_iniciar
    on_shutdown = al_terminar
    redis_settings = RedisSettings.from_dsn(get_config().redis_url)
    keep_result = 0
    max_jobs = 2
    job_timeout = 600
