"""Soporte para el módulo Chatbot del backoffice (panel Flask).

- conversacion.origen: separa las pruebas del personal ('backoffice') de las consultas
  reales de pacientes ('web'), para que no ensucien métricas ni pendientes.
- feedback.revisado: el feedback negativo también se puede dar por revisado.
- v_pendientes: agrega una clave estable por fila (para marcarla como revisada desde el
  panel) y excluye lo que vino del backoffice.
- Permisos de lectura para el usuario del panel (flask_user), si existe.

Revision ID: 0004
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE chatbot.conversacion
      ADD COLUMN origen text NOT NULL DEFAULT 'web' CHECK (origen IN ('web', 'backoffice'));
    ALTER TABLE chatbot.feedback
      ADD COLUMN revisado boolean NOT NULL DEFAULT false;

    DROP VIEW chatbot.v_pendientes;
    CREATE VIEW chatbot.v_pendientes AS
    SELECT p.motivo                  AS tipo,
           p.texto_normalizado       AS clave,
           p.ejemplo                 AS pregunta,
           p.veces,
           p.ultima_vez,
           NULL::text                AS respuesta,
           NULL::text                AS comentario
      FROM chatbot.pregunta_sin_respuesta p
     WHERE NOT p.revisada
    UNION ALL
    SELECT 'feedback_negativo', m.id::text, m.pregunta_anonimizada, 1, f.created_at, m.respuesta, f.comentario
      FROM chatbot.feedback f
      JOIN chatbot.mensaje m      ON m.id = f.mensaje_id
      JOIN chatbot.conversacion c ON c.id = m.conversacion_id
     WHERE NOT f.util AND NOT f.revisado AND c.origen = 'web';

    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT SELECT ON chatbot.v_pendientes TO chatbot_app;
      END IF;
      -- Panel (backoffice): lee métricas y pendientes, y solo puede marcar como revisado.
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'flask_user') THEN
        GRANT USAGE ON SCHEMA chatbot TO flask_user;
        GRANT SELECT ON ALL TABLES IN SCHEMA chatbot TO flask_user;
        GRANT UPDATE (revisada) ON chatbot.pregunta_sin_respuesta TO flask_user;
        GRANT UPDATE (revisado) ON chatbot.feedback TO flask_user;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DROP VIEW chatbot.v_pendientes;
    CREATE VIEW chatbot.v_pendientes AS
    SELECT 'sin_informacion'::text AS tipo, p.ejemplo AS pregunta, p.veces, p.ultima_vez, NULL::text AS respuesta,
           NULL::text AS comentario
      FROM chatbot.pregunta_sin_respuesta p WHERE p.motivo = 'sin_informacion' AND NOT p.revisada
    UNION ALL
    SELECT 'fuera_de_alcance', p.ejemplo, p.veces, p.ultima_vez, NULL, NULL
      FROM chatbot.pregunta_sin_respuesta p WHERE p.motivo = 'fuera_de_alcance' AND NOT p.revisada
    UNION ALL
    SELECT 'feedback_negativo', m.pregunta_anonimizada, 1, f.created_at, m.respuesta, f.comentario
      FROM chatbot.feedback f JOIN chatbot.mensaje m ON m.id = f.mensaje_id WHERE NOT f.util;
    ALTER TABLE chatbot.feedback DROP COLUMN revisado;
    ALTER TABLE chatbot.conversacion DROP COLUMN origen;
    """)
