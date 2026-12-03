from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str = "redis://redis:6379/0"

    google_api_key: str | None = None
    llm_modelo: str = "google:gemini-flash-latest"
    # Lista separada por comas; se prueban en orden si el principal falla (503 "high demand", 429, 404).
    llm_modelo_respaldo: str = ""
    # El razonamiento interno ("thinking") multiplica la latencia y no aporta en esta tarea.
    llm_thinking: bool = False
    llm_timeout_seg: float = 15
    embedding_modelo: str = "google:gemini-embedding-001"
    embedding_dimensiones: int = 768

    contacto_telefono: str = "(011) 0000-0000"
    contacto_whatsapp: str = ""
    zona_horaria: str = "America/Argentina/Buenos_Aires"
    cors_origins: str = "http://localhost:8090"
    ip_hash_salt: str = "cambiar"

    # Límites
    max_largo_mensaje: int = 600
    rate_limit_mensajes: int = 20
    rate_limit_ventana_seg: int = 300
    historial_turnos: int = 3
    historial_ttl_seg: int = 1800
    cache_ttl_seg: int = 600

    # Búsqueda: umbrales mínimos para considerar que un resultado es relevante
    umbral_trigrama: float = 0.45
    umbral_vector: float = 0.70
    max_resultados: int = 5

    @property
    def modelos_respaldo(self) -> list[str]:
        return [m.strip() for m in self.llm_modelo_respaldo.split(",") if m.strip()]

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def embeddings_habilitados(self) -> bool:
        # Con Vertex AI las credenciales vienen de GOOGLE_APPLICATION_CREDENTIALS.
        return bool(self.google_api_key) or self.embedding_modelo.startswith("google-cloud:")


@lru_cache
def get_config() -> Config:
    return Config()
