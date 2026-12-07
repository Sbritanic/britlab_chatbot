"""Excepciones de sede: rango de fechas (fecha_hasta) en la vista.

public.sede_excepcion ahora admite un rango de fechas (fecha_hasta) y una
excepción "horario habitual" (sólo leyenda informativa, sin cerrar ni cambiar
el horario: cerrado=false, desde/hasta NULL) -- ver migracion_horarios_ajuste.sql
del backoffice, que agregó esa columna y relajó el check de desde/hasta para
permitir ese caso. La vista no traía fecha_hasta: repositorio.py (función
sedes_y_horarios) no podía armar el rango completo ni distinguir "horario
habitual" de "horario especial" (de hecho crasheaba formateando None como
hora en ese caso) -- se corrige junto con esta migración.

Revision ID: 0006
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DROP VIEW chatbot.v_sede_excepcion;
    CREATE VIEW chatbot.v_sede_excepcion AS
    SELECT x.sede_id, x.fecha, x.fecha_hasta, x.cerrado, x.desde, x.hasta, x.motivo
      FROM public.sede_excepcion x
     WHERE x.sede_id IS NULL OR x.sede_id IN (SELECT id FROM chatbot.v_sede);

    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT SELECT ON chatbot.v_sede_excepcion TO chatbot_app;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DROP VIEW chatbot.v_sede_excepcion;
    CREATE VIEW chatbot.v_sede_excepcion AS
    SELECT x.sede_id, x.fecha, x.cerrado, x.desde, x.hasta, x.motivo
      FROM public.sede_excepcion x
     WHERE x.sede_id IS NULL OR x.sede_id IN (SELECT id FROM chatbot.v_sede);

    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT SELECT ON chatbot.v_sede_excepcion TO chatbot_app;
      END IF;
    END $$;
    """)
