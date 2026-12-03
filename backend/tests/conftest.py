import os

os.environ.setdefault("DATABASE_URL", "postgresql://test@localhost/test")

import pytest  # noqa: E402

from app.repositorio import Estudio, Faq, Sede  # noqa: E402


class RepoFalso:
    """Repositorio en memoria con dos estudios, una FAQ y una sede."""

    def __init__(self):
        self.estudios = {
            10: Estudio(10, "ANTIGENO PROSTATICO ESPECIFICO TOTAL", "661000", "PSA-T", ["PSA"], "Suero",
                        "**Preparación previa:**\nAyuno de 4 horas.", 1),
            11: Estudio(11, "AMONEMIA", "660031", "AMON", [], "Plasma", "", 2),
            12: Estudio(12, "ACIDO FOLICO", "660352", "FOLICO", [], None, "Ayuno de 4 horas.", 1),
            13: Estudio(13, "ANTICOAGULANTE LUPICO", "662709", "LUPICO", [], None,
                        "Muestra: SANGRE\n\nPreparación previa: Ayuno de 8 horas.", 3),
        }
        self.faqs = {5: Faq(5, "¿Cómo retiro mis resultados?", "Por la web con tu número de protocolo.", "Resultados")}
        self.mensajes: list[dict] = []
        self.sin_respuesta: list[str] = []
        self.motivos: list[str] = []

    async def buscar_estudios(self, consulta, embedding=None):
        c = consulta.lower()
        return [e for e in self.estudios.values()
                if c in e.nombre.lower() or any(c == a.lower() for a in e.alias)]

    async def buscar_faqs(self, consulta, embedding=None):
        return [f for f in self.faqs.values() if "resultado" in consulta.lower()]

    async def obtener_estudios(self, ids):
        return [self.estudios[i] for i in ids if i in self.estudios]

    async def sedes_y_horarios(self, desde, dias=14):
        return [Sede(1, "Sede Central", "Av. Ejemplo 1234", "CABA", "(011) 0000-0000", None, None, None,
                     {"Extracciones": ["lunes 07:00–11:00"]}, [])]

    async def asegurar_conversacion(self, *a):
        pass

    async def guardar_mensaje(self, **campos):
        self.mensajes.append(campos)
        return len(self.mensajes)

    async def registrar_sin_respuesta(self, texto, motivo="sin_informacion"):
        self.sin_respuesta.append(texto)
        self.motivos.append(motivo)


class RedisFalso:
    def __init__(self):
        self.datos = {}

    async def get(self, k):
        return self.datos.get(k)

    async def set(self, k, v, ex=None):
        self.datos[k] = v


@pytest.fixture
def repo():
    return RepoFalso()


@pytest.fixture
def redis():
    return RedisFalso()
