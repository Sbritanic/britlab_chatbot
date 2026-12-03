"""Lista los modelos de Gemini disponibles para la API key configurada.

Uso:  make modelos
"""
import os

from google import genai


def main() -> None:
    cliente = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    print("Modelos de texto (usar como LLM_MODELO=google:<nombre>):")
    for m in cliente.models.list():
        acciones = getattr(m, "supported_actions", None) or []
        nombre = m.name.removeprefix("models/")
        if "generateContent" in acciones and "gemini" in nombre:
            print(f"  {nombre}")
    print("\nModelos de embeddings (EMBEDDING_MODELO=google:<nombre>):")
    for m in cliente.models.list():
        acciones = getattr(m, "supported_actions", None) or []
        if "embedContent" in acciones:
            print(f"  {m.name.removeprefix('models/')}")


if __name__ == "__main__":
    main()
