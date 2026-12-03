"""Triggers que avisan al worker (LISTEN/NOTIFY) cuando cambia el contenido.

El aviso solo lleva el nombre de la tabla: el worker reconcilia ese tipo de
contenido completo comparando hashes, así que solo regenera lo que cambió.

Revision ID: 0002
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLAS = ("estudio", "estudio_colega", "estudio_alias", "muestra", "faq",
          "sede", "sede_horario", "sede_excepcion")


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION chatbot.avisar_cambio() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
      -- Postgres agrupa avisos idénticos dentro de una misma transacción,
      -- así que una carga masiva genera un único aviso por tabla.
      PERFORM pg_notify('chatbot_reindex', TG_TABLE_NAME);
      RETURN NULL;
    END;
    $$;
    """)
    for tabla in TABLAS:
        op.execute(f"""
        CREATE TRIGGER chatbot_aviso_{tabla}
        AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON public.{tabla}
        FOR EACH STATEMENT EXECUTE FUNCTION chatbot.avisar_cambio();
        """)


def downgrade() -> None:
    for tabla in TABLAS:
        op.execute(f"DROP TRIGGER IF EXISTS chatbot_aviso_{tabla} ON public.{tabla}")
    op.execute("DROP FUNCTION IF EXISTS chatbot.avisar_cambio()")
