"""Flujo completo con un LLM simulado (FunctionModel): sin red ni base de datos."""
from uuid import uuid4

from pydantic_ai import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.chat import ServicioChat
from app.config import Config


def config() -> Config:
    return Config(database_url="postgresql://x", contacto_telefono="(011) 1234-5678")


def modelo_guionado(*pasos):
    """Cada paso es (herramienta, args); el último es la salida final."""
    def responder(mensajes, info: AgentInfo):
        llamadas = sum(1 for m in mensajes if isinstance(m, ModelResponse))
        nombre, args = pasos[min(llamadas, len(pasos) - 1)]
        if nombre == "final":
            nombre = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(nombre, args)])
    return FunctionModel(responder)


async def ejecutar(servicio, texto, conv=None):
    eventos = [e async for e in servicio.responder(texto, conv or uuid4(), "iphash")]
    return [e for e in eventos if e["evento"] == "estado"], eventos[-1]


async def test_estudio_agrega_preparacion_textual(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "PSA"}),
        ("final", {"intencion": "estudio", "texto": "Para el PSA:", "estudio_ids": [10]}),
    )
    estados, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "¿Ayuno para el PSA?")
    assert estados[0]["texto"] == "Buscando el estudio…"
    assert final["resultado"] == "respondida"
    assert "Ayuno de 4 horas." in final["texto"]           # copiado textual de la base
    assert "Demora estimada de resultados: 1 día." in final["texto"]
    assert final["fuentes"] == [{"tipo": "estudio", "id": 10, "codigo": "661000"}]
    assert repo.mensajes[0]["tokens_entrada"] > 0


async def test_estudio_sin_indicaciones_no_inventa(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "amonemia"}),
        ("final", {"intencion": "estudio", "texto": "Sobre la amonemia:", "estudio_ids": [11]}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "amonemia preparación")
    assert "No tenemos indicaciones de preparación cargadas" in final["texto"]


async def test_grounding_rechaza_ids_inventados(repo, redis):
    # Primero cita un ID que nunca buscó; el validador le pide reintentar y en el 2º intento busca.
    modelo = modelo_guionado(
        ("final", {"intencion": "estudio", "texto": "x", "estudio_ids": [10]}),
        ("buscar_estudio", {"nombre_estudio": "PSA"}),
        ("final", {"intencion": "estudio", "texto": "Para el PSA:", "estudio_ids": [10]}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "psa")
    assert final["resultado"] == "respondida"
    assert "Ayuno de 4 horas." in final["texto"]


async def test_sin_resultados_deriva_al_telefono(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "tomografía"}),
        ("final", {"intencion": "estudio", "texto": "No encontré", "sin_informacion": True}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "¿hacen tomografías?")
    assert final["resultado"] == "sin_informacion"
    assert "(011) 1234-5678" in final["texto"]
    assert repo.sin_respuesta == ["¿hacen tomografías?"]


async def test_fuera_de_alcance_usa_mensaje_fijo(repo, redis):
    modelo = modelo_guionado(("final", {"intencion": "fuera_de_alcance", "texto": "La diabetes es..."}))
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "¿qué es la diabetes?")
    assert final["resultado"] == "fuera_de_alcance"
    assert "diabetes" not in final["texto"]


async def test_urgencia_no_llama_al_llm(repo, redis):
    def nunca(*_):
        raise AssertionError("no debería llamar al modelo")
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, FunctionModel(nunca)),
                              "tengo dolor de pecho")
    assert final["resultado"] == "urgencia" and "107" in final["texto"]


async def test_datos_personales_no_llegan_al_modelo(repo, redis):
    vistos = []

    def responder(mensajes, info):
        vistos.append(str(mensajes))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,
                                                 {"intencion": "saludo", "texto": "¡Hola!"})])
    await ejecutar(ServicioChat(config(), repo, redis, None, FunctionModel(responder)),
                   "Hola soy Juan Pérez, DNI 30.456.789")
    assert "30.456.789" not in vistos[0] and "Pérez" not in vistos[0]
    assert repo.mensajes[0]["pii_detectada"] == ["DNI", "PERSONA"]


async def test_error_del_modelo_responde_mensaje_fijo(repo, redis):
    def falla(*_):
        raise RuntimeError("cuota agotada")
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, FunctionModel(falla)), "hola")
    assert final["resultado"] == "error"
    assert "cuota agotada" in repo.mensajes[0]["error_detalle"]


async def test_estudio_sin_indicaciones_aunque_el_modelo_marque_sin_informacion(repo, redis):
    # Caso real de la evaluación: el modelo vio tiene_indicaciones_cargadas=false y marcó sin_informacion.
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "amonemia"}),
        ("final", {"intencion": "estudio", "texto": "Sobre la amonemia:", "estudio_ids": [11],
                   "sin_informacion": True}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "¿Cómo me preparo para la amonemia?")
    assert final["resultado"] == "respondida"
    assert "No tenemos indicaciones de preparación cargadas" in final["texto"]


async def test_varios_estudios_pregunta_si_son_el_mismo_dia(repo, redis):
    # Responde sin preguntar: el validador lo obliga a preguntar si son el mismo día.
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "acido folico"}),
        ("buscar_estudio", {"nombre_estudio": "anticoagulante lupico"}),
        ("final", {"intencion": "estudio", "texto": "Preparación:", "estudio_ids": [12, 13]}),
        ("final", {"intencion": "estudio", "texto": "¿Te los vas a hacer el mismo día?",
                   "estudio_ids": [12, 13], "pide_aclaracion": True}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "ácido fólico y lúpico")
    assert final["texto"] == "¿Te los vas a hacer el mismo día?"
    assert "Ayuno" not in final["texto"]


async def test_mismo_dia_rige_el_ayuno_mas_largo(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "acido folico"}),
        ("buscar_estudio", {"nombre_estudio": "anticoagulante lupico"}),
        ("final", {"intencion": "estudio", "texto": "Perfecto.", "estudio_ids": [12, 13], "mismo_dia": "si"}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "me los hago juntos")
    assert "**8 horas de ayuno**" in final["texto"]
    assert "ACIDO FOLICO: 4 horas" in final["texto"] and "ANTICOAGULANTE LUPICO: 8 horas" in final["texto"]
    assert "Ayuno de 4 horas." in final["texto"]       # siguen las indicaciones textuales de cada uno


async def test_mismo_dia_con_estudio_sin_indicaciones_no_calcula(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "acido folico"}),
        ("buscar_estudio", {"nombre_estudio": "amonemia"}),
        ("final", {"intencion": "estudio", "texto": "Bien.", "estudio_ids": [12, 11], "mismo_dia": "si"}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "folico y amonemia juntos")
    assert "No podemos calcular el ayuno combinado" in final["texto"] and "AMONEMIA" in final["texto"]


async def test_dias_distintos_cada_uno_su_preparacion(repo, redis):
    modelo = modelo_guionado(
        ("buscar_estudio", {"nombre_estudio": "acido folico"}),
        ("buscar_estudio", {"nombre_estudio": "anticoagulante lupico"}),
        ("final", {"intencion": "estudio", "texto": "Ok.", "estudio_ids": [12, 13], "mismo_dia": "no"}),
    )
    _, final = await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "en días distintos")
    assert "días distintos" in final["texto"] and "8 horas de ayuno" not in final["texto"]


async def test_fuera_de_alcance_tambien_queda_registrado(repo, redis):
    modelo = modelo_guionado(("final", {"intencion": "fuera_de_alcance", "texto": "x"}))
    await ejecutar(ServicioChat(config(), repo, redis, None, modelo), "¿qué es la diabetes?")
    assert repo.motivos == ["fuera_de_alcance"]
