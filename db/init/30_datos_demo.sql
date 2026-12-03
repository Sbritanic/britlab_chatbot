-- =============================================================================
-- DATOS DE EJEMPLO — SOLO PARA PRUEBAS LOCALES. No aplicar en producción.
-- La sede, los horarios y las FAQs son inventados para poder probar el bot.
-- =============================================================================

INSERT INTO public.sede (nombre, direccion, localidad, telefono, link_maps, accesibilidad, habilitar_ia)
VALUES ('Sede Central (EJEMPLO)', 'Av. Ejemplo 1234', 'CABA', '(011) 0000-0000',
        'https://maps.google.com/?q=Av.+Ejemplo+1234', 'Dato de ejemplo: acceso con rampa.', true);

-- Lunes a viernes: extracciones 7 a 11, atención 7 a 17. Sábados: extracciones 8 a 11.
INSERT INTO public.sede_horario (sede_id, servicio, dia_semana, desde, hasta)
SELECT 1, 'extraccion', d, '07:00'::time, '11:00'::time FROM generate_series(1, 5) d
UNION ALL
SELECT 1, 'atencion',   d, '07:00', '17:00' FROM generate_series(1, 5) d
UNION ALL
SELECT 1, 'extraccion', 6, '08:00', '11:00';

INSERT INTO public.sede_excepcion (sede_id, fecha, cerrado, motivo) VALUES
  (NULL, '2026-12-08', true, 'Feriado: Inmaculada Concepción de María'),
  (NULL, '2026-12-25', true, 'Navidad');

-- Alias reales de abreviaturas médicas para estudios del dump.
INSERT INTO public.estudio_alias (id_estudio, alias)
SELECT e.id, a.alias
FROM (VALUES ('661000', 'PSA'), ('661000', 'antigeno prostatico'),
             ('660051', 'ASO'), ('660020', 'AFP')) AS a(codigo, alias)
JOIN public.estudio e ON e.codigo_hexalis = a.codigo;

-- FAQs de ejemplo (la base real no tiene ninguna habilitada para la IA todavía).
INSERT INTO public.faq (pregunta, respuesta, categoria, disponible_web, disponible_ia, estado) VALUES
  ('¿Cómo retiro mis resultados?',
   'Respuesta de EJEMPLO: los resultados se pueden retirar en la sede presentando el comprobante.',
   'DEMO', false, true, 'activo'),
  ('¿Tengo que llevar la orden médica?',
   'Respuesta de EJEMPLO: sí, es necesario presentar la orden médica vigente.',
   'DEMO', false, true, 'activo');
