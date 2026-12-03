-- Permisos del rol chatbot_app (con el que corren api y worker).
-- Las migraciones los otorgan solas si el rol ya existe. Si el rol se creó DESPUÉS de correr
-- "migrate", aplicar este archivo (es idempotente):
--   docker exec -i postgres_prod psql -U flask_user -d lab_db_prod < db/permisos_chatbot_app.sql
GRANT USAGE ON SCHEMA chatbot TO chatbot_app;
GRANT SELECT ON chatbot.v_estudio, chatbot.v_faq, chatbot.v_sede,
                chatbot.v_sede_horario, chatbot.v_sede_excepcion,
                chatbot.v_metricas_diarias, chatbot.v_costo_por_intencion,
                chatbot.v_pendientes TO chatbot_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON chatbot.documento, chatbot.conversacion,
      chatbot.mensaje, chatbot.feedback, chatbot.pregunta_sin_respuesta TO chatbot_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA chatbot TO chatbot_app;
