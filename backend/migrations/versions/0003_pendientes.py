"""Preguntas pendientes: sin respuesta, fuera de alcance y con feedback negativo.

Revision ID: 0003
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE chatbot.pregunta_sin_respuesta
      ADD COLUMN motivo text NOT NULL DEFAULT 'sin_informacion'
          CHECK (motivo IN ('sin_informacion', 'fuera_de_alcance')),
      ADD COLUMN revisada boolean NOT NULL DEFAULT false;

    -- Todo lo que conviene revisar para crear o mejorar FAQs, en un solo lugar.
    CREATE VIEW chatbot.v_pendientes AS
    SELECT 'sin_informacion'::text   AS tipo, p.ejemplo AS pregunta, p.veces, p.ultima_vez, NULL::text AS respuesta,
           NULL::text AS comentario
      FROM chatbot.pregunta_sin_respuesta p
     WHERE p.motivo = 'sin_informacion' AND NOT p.revisada
    UNION ALL
    SELECT 'fuera_de_alcance', p.ejemplo, p.veces, p.ultima_vez, NULL, NULL
      FROM chatbot.pregunta_sin_respuesta p
     WHERE p.motivo = 'fuera_de_alcance' AND NOT p.revisada
    UNION ALL
    SELECT 'feedback_negativo', m.pregunta_anonimizada, 1, f.created_at, m.respuesta, f.comentario
      FROM chatbot.feedback f
      JOIN chatbot.mensaje m ON m.id = f.mensaje_id
     WHERE NOT f.util;

    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT SELECT ON chatbot.v_pendientes TO chatbot_app;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS chatbot.v_pendientes")
    op.execute("ALTER TABLE chatbot.pregunta_sin_respuesta DROP COLUMN motivo, DROP COLUMN revisada")
