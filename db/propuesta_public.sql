-- =============================================================================
-- Propuesta de tablas nuevas para el schema "public" (las administra el panel).
--
-- Sedes, horarios, feriados y alias de estudios no existen hoy en la base.
-- El equipo que mantiene el panel debería incorporarlas a sus migraciones y
-- sumar el ABM correspondiente. En local se crean automáticamente.
-- =============================================================================

CREATE TABLE public.sede (
    id              serial PRIMARY KEY,
    nombre          varchar(150) NOT NULL,
    direccion       varchar(255) NOT NULL,
    localidad       varchar(150),
    telefono        varchar(50),
    whatsapp        varchar(50),
    email           varchar(150),
    link_maps       text,
    lat             numeric(9,6),
    lng             numeric(9,6),
    accesibilidad   text,          -- cómo llegar, rampas, estacionamiento, etc.
    habilitar_ia    boolean NOT NULL DEFAULT false,
    estado          varchar(20) NOT NULL DEFAULT 'activo'
                    CHECK (estado IN ('activo', 'inactivo')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Horario semanal. dia_semana ISO: 1 = lunes ... 7 = domingo.
CREATE TABLE public.sede_horario (
    id          serial PRIMARY KEY,
    sede_id     integer NOT NULL REFERENCES public.sede(id) ON DELETE CASCADE,
    servicio    varchar(30) NOT NULL
                CHECK (servicio IN ('atencion', 'extraccion', 'entrega_resultados')),
    dia_semana  smallint NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),
    desde       time NOT NULL,
    hasta       time NOT NULL CHECK (hasta > desde),
    observacion text
);
CREATE INDEX idx_sede_horario_sede ON public.sede_horario (sede_id);

-- Feriados y días especiales. sede_id NULL = aplica a todas las sedes.
CREATE TABLE public.sede_excepcion (
    id       serial PRIMARY KEY,
    sede_id  integer REFERENCES public.sede(id) ON DELETE CASCADE,
    fecha    date NOT NULL,
    cerrado  boolean NOT NULL DEFAULT true,
    desde    time,
    hasta    time,
    motivo   varchar(255),
    CHECK (cerrado OR (desde IS NOT NULL AND hasta IS NOT NULL))
);
CREATE INDEX idx_sede_excepcion_fecha ON public.sede_excepcion (fecha);

-- Nombres alternativos con los que los pacientes buscan un estudio ("PSA", "eco").
CREATE TABLE public.estudio_alias (
    id          serial PRIMARY KEY,
    id_estudio  integer NOT NULL REFERENCES public.estudio(id) ON DELETE CASCADE,
    alias       varchar(150) NOT NULL
);
CREATE UNIQUE INDEX uq_estudio_alias ON public.estudio_alias (id_estudio, lower(alias));

ALTER TABLE public.sede OWNER TO flask_user;
ALTER TABLE public.sede_horario OWNER TO flask_user;
ALTER TABLE public.sede_excepcion OWNER TO flask_user;
ALTER TABLE public.estudio_alias OWNER TO flask_user;
