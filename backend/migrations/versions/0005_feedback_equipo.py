"""Feedback del equipo (backoffice) visible en pendientes.

Hasta ahora v_pendientes excluía a propósito el feedback 👎 dejado desde la
ventana de prueba del backoffice (c.origen = 'backoffice'), porque esa ventana
no tenía botones de feedback todavía. Ahora que el panel permite marcar
"no útil" también ahí (así el equipo que mantiene Estudios/FAQ puede usar el
chatbot y reportar/corregir lo que está mal), esos reportes tienen que
aparecer en pendientes igual que los de pacientes — pero hay que poder
distinguir unos de otros en el panel, así que se agrega la columna `origen`.

Revision ID: 0005
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DROP VIEW chatbot.v_pendientes;
    CREATE VIEW chatbot.v_pendientes AS
    SELECT p.motivo                  AS tipo,
           p.texto_normalizado       AS clave,
           p.ejemplo                 AS pregunta,
           p.veces,
           p.ultima_vez,
           NULL::text                AS respuesta,
           NULL::text                AS comentario,
           'web'::text               AS origen
      FROM chatbot.pregunta_sin_respuesta p
     WHERE NOT p.revisada
    UNION ALL
    SELECT 'feedback_negativo', m.id::text, m.pregunta_anonimizada, 1, f.created_at, m.respuesta, f.comentario,
           c.origen
      FROM chatbot.feedback f
      JOIN chatbot.mensaje m      ON m.id = f.mensaje_id
      JOIN chatbot.conversacion c ON c.id = m.conversacion_id
     WHERE NOT f.util AND NOT f.revisado;

    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT SELECT ON chatbot.v_pendientes TO chatbot_app;
      END IF;
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'flask_user') THEN
        GRANT SELECT ON chatbot.v_pendientes TO flask_user;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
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
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'flask_user') THEN
        GRANT SELECT ON chatbot.v_pendientes TO flask_user;
      END IF;
    END $$;
    """)
