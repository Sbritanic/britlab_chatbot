"""Schema chatbot: extensiones, vistas sobre public, tablas propias y métricas.

Revision ID: 0001
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Debe coincidir con EMBEDDING_DIMENSIONES.
DIMENSIONES = 768

# BRITLAB en public.colega. Solo se exponen los estudios propios, no los de colegas.
COLEGA_PROPIO_ID = 1


def upgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF to_regclass('public.sede') IS NULL OR to_regclass('public.estudio_alias') IS NULL THEN
        RAISE EXCEPTION 'Faltan las tablas public.sede / sede_horario / sede_excepcion / estudio_alias. '
                        'Aplicar primero db/propuesta_public.sql';
      END IF;
    END $$;
    """)

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")

    # Búsqueda de texto en español que ignora acentos ("ecografia" = "ecografía").
    op.execute("""
    CREATE TEXT SEARCH CONFIGURATION chatbot.es (COPY = pg_catalog.spanish);
    ALTER TEXT SEARCH CONFIGURATION chatbot.es
      ALTER MAPPING FOR hword, hword_part, word WITH unaccent, spanish_stem;
    """)

    # ------------------------------------------------------------------ vistas
    # Las vistas son la única puerta del chatbot a los datos del panel: se ejecutan
    # con los permisos de su dueño, así el rol chatbot_app no necesita acceso a public.
    op.execute(f"""
    CREATE VIEW chatbot.v_estudio AS
    SELECT ec.id,
           ec.id_estudio,
           e.codigo_hexalis           AS codigo,
           e.descripcion              AS nombre,
           ec.nemonico_datatech       AS nemonico,
           mu.nombre                  AS muestra,
           ec.indicaciones_pacientes  AS indicaciones_html,
           ec.dias_demora,
           COALESCE((SELECT array_agg(a.alias ORDER BY a.alias)
                       FROM public.estudio_alias a
                      WHERE a.id_estudio = e.id), '{{}}') AS alias,
           ec.updated_at
      FROM public.estudio_colega ec
      JOIN public.estudio e   ON e.id = ec.id_estudio
      LEFT JOIN public.muestra mu ON mu.id = ec.id_muestra
     WHERE ec.habilitar_ia
       AND ec.estado = 'activo'
       AND ec.colega_id = {COLEGA_PROPIO_ID};

    CREATE VIEW chatbot.v_faq AS
    SELECT id, pregunta, respuesta AS respuesta_html, categoria, updated_at
      FROM public.faq
     WHERE disponible_ia AND estado = 'activo';

    CREATE VIEW chatbot.v_sede AS
    SELECT id, nombre, direccion, localidad, telefono, whatsapp, email,
           link_maps, accesibilidad
      FROM public.sede
     WHERE habilitar_ia AND estado = 'activo';

    CREATE VIEW chatbot.v_sede_horario AS
    SELECT h.sede_id, h.servicio, h.dia_semana, h.desde, h.hasta, h.observacion
      FROM public.sede_horario h
      JOIN chatbot.v_sede s ON s.id = h.sede_id;

    CREATE VIEW chatbot.v_sede_excepcion AS
    SELECT x.sede_id, x.fecha, x.cerrado, x.desde, x.hasta, x.motivo
      FROM public.sede_excepcion x
     WHERE x.sede_id IS NULL OR x.sede_id IN (SELECT id FROM chatbot.v_sede);
    """)

    # ------------------------------------------------------- tablas del chatbot
    op.execute(f"""
    -- Índice de búsqueda: una fila por estudio/FAQ habilitado. Lo mantiene el worker.
    CREATE TABLE chatbot.documento (
        id          bigserial PRIMARY KEY,
        origen      text NOT NULL CHECK (origen IN ('estudio', 'faq')),
        origen_id   integer NOT NULL,
        titulo      text NOT NULL,
        claves      text NOT NULL,          -- nombre, alias y códigos normalizados (sin acentos)
        contenido   text NOT NULL,          -- texto que se convierte en embedding
        hash        text NOT NULL,          -- para detectar cambios en la reconciliación
        embedding   vector({DIMENSIONES}),
        tsv         tsvector GENERATED ALWAYS AS
                    (to_tsvector('chatbot.es', titulo || ' ' || contenido)) STORED,
        updated_at  timestamptz NOT NULL DEFAULT now(),
        UNIQUE (origen, origen_id)
    );
    CREATE INDEX idx_documento_tsv    ON chatbot.documento USING gin (tsv);
    CREATE INDEX idx_documento_claves ON chatbot.documento USING gin (claves gin_trgm_ops);
    CREATE INDEX idx_documento_emb    ON chatbot.documento USING hnsw (embedding vector_cosine_ops);

    CREATE TABLE chatbot.conversacion (
        id          uuid PRIMARY KEY,
        ip_hash     text,
        created_at  timestamptz NOT NULL DEFAULT now()
    );

    CREATE TABLE chatbot.mensaje (
        id                   bigserial PRIMARY KEY,
        conversacion_id      uuid NOT NULL REFERENCES chatbot.conversacion(id) ON DELETE CASCADE,
        pregunta_anonimizada text NOT NULL,
        pii_detectada        text[] NOT NULL DEFAULT '{{}}',
        respuesta            text NOT NULL,
        intencion            text,
        resultado            text NOT NULL CHECK (resultado IN
                             ('respondida', 'sin_informacion', 'fuera_de_alcance', 'bloqueada', 'urgencia', 'error')),
        fuentes              jsonb NOT NULL DEFAULT '[]',
        modelo               text,
        tokens_entrada       integer,
        tokens_salida        integer,
        costo_usd            numeric(12, 6),
        latencia_ms          integer,
        desde_cache          boolean NOT NULL DEFAULT false,
        error_detalle        text,
        created_at           timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX idx_mensaje_fecha ON chatbot.mensaje (created_at);

    CREATE TABLE chatbot.feedback (
        mensaje_id  bigint PRIMARY KEY REFERENCES chatbot.mensaje(id) ON DELETE CASCADE,
        util        boolean NOT NULL,
        comentario  text,
        created_at  timestamptz NOT NULL DEFAULT now()
    );

    -- Insumo para crear FAQs nuevas: lo que se preguntó y el bot no pudo responder.
    CREATE TABLE chatbot.pregunta_sin_respuesta (
        texto_normalizado text PRIMARY KEY,
        ejemplo           text NOT NULL,
        veces             integer NOT NULL DEFAULT 1,
        primera_vez       timestamptz NOT NULL DEFAULT now(),
        ultima_vez        timestamptz NOT NULL DEFAULT now()
    );
    """)

    # ----------------------------------------------------------------- métricas
    op.execute("""
    CREATE VIEW chatbot.v_metricas_diarias AS
    SELECT date_trunc('day', m.created_at)::date                         AS dia,
           count(DISTINCT m.conversacion_id)                             AS conversaciones,
           count(*)                                                      AS mensajes,
           count(*) FILTER (WHERE m.resultado = 'respondida')            AS respondidas,
           count(*) FILTER (WHERE m.resultado = 'sin_informacion')       AS sin_informacion,
           count(*) FILTER (WHERE m.resultado = 'fuera_de_alcance')      AS fuera_de_alcance,
           count(*) FILTER (WHERE m.resultado = 'bloqueada')             AS bloqueadas,
           count(*) FILTER (WHERE m.resultado = 'urgencia')              AS urgencias,
           count(*) FILTER (WHERE m.resultado = 'error')                 AS errores,
           count(f.mensaje_id) FILTER (WHERE f.util)                     AS feedback_positivo,
           count(f.mensaje_id) FILTER (WHERE NOT f.util)                 AS feedback_negativo,
           round(coalesce(sum(m.costo_usd), 0), 4)                       AS costo_usd,
           sum(m.tokens_entrada)                                         AS tokens_entrada,
           sum(m.tokens_salida)                                          AS tokens_salida,
           round(avg(m.latencia_ms))                                     AS latencia_promedio_ms
      FROM chatbot.mensaje m
      LEFT JOIN chatbot.feedback f ON f.mensaje_id = m.id
     GROUP BY 1;

    CREATE VIEW chatbot.v_costo_por_intencion AS
    SELECT date_trunc('month', created_at)::date AS mes,
           coalesce(intencion, 'sin_clasificar')  AS intencion,
           count(*)                               AS mensajes,
           round(coalesce(sum(costo_usd), 0), 4)  AS costo_usd
      FROM chatbot.mensaje
     GROUP BY 1, 2;
    """)

    # ----------------------------------------------------------------- permisos
    op.execute("""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chatbot_app') THEN
        GRANT USAGE ON SCHEMA chatbot TO chatbot_app;
        GRANT SELECT ON chatbot.v_estudio, chatbot.v_faq, chatbot.v_sede,
                        chatbot.v_sede_horario, chatbot.v_sede_excepcion,
                        chatbot.v_metricas_diarias, chatbot.v_costo_por_intencion TO chatbot_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON chatbot.documento, chatbot.conversacion,
              chatbot.mensaje, chatbot.feedback, chatbot.pregunta_sin_respuesta TO chatbot_app;
        GRANT USAGE ON ALL SEQUENCES IN SCHEMA chatbot TO chatbot_app;
      ELSE
        RAISE WARNING 'No existe el rol chatbot_app: crear el rol y volver a otorgar permisos';
      END IF;
    END $$;
    """)


def downgrade() -> None:
    for vista in ("v_costo_por_intencion", "v_metricas_diarias", "v_sede_excepcion",
                  "v_sede_horario", "v_sede", "v_faq", "v_estudio"):
        op.execute(f"DROP VIEW IF EXISTS chatbot.{vista}")
    for tabla in ("pregunta_sin_respuesta", "feedback", "mensaje", "conversacion", "documento"):
        op.execute(f"DROP TABLE IF EXISTS chatbot.{tabla}")
    op.execute("DROP TEXT SEARCH CONFIGURATION IF EXISTS chatbot.es")
