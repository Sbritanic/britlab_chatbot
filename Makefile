COMPOSE = docker compose --profile local --profile publico

.PHONY: help up up-backoffice down logs ps test eval modelos psql metricas sin-respuesta pendientes pendientes-csv reindexar reset-db up-eval

help:
	@echo "make up            Levanta todo (local, con Postgres de prueba cargado con britlab.sql)"
	@echo "make up-backoffice Levanta solo lo que usa el backoffice (sin widget público ni puerto 8090)"
	@echo "make down          Detiene los contenedores"
	@echo "make logs          Logs de api y worker"
	@echo "make test          Tests unitarios (sin red ni base)"
	@echo "make eval          Evalúa el bot contra el set de preguntas golden (usa Gemini)"
	@echo "make modelos       Lista los modelos de Gemini disponibles para tu API key"
	@echo "make metricas      Métricas diarias (mensajes, resultados, feedback, costo)"
	@echo "make pendientes     Sin respuesta, fuera de alcance y feedback 👎 (para crear FAQs)"
	@echo "make pendientes-csv Exporta los pendientes a pendientes.csv (para Excel)"
	@echo "make psql          Consola SQL de la base local"
	@echo "make reset-db      Borra la base local y la vuelve a cargar desde britlab.sql"

up:
	@test -f .env || (echo "Falta .env: cp .env.example .env y completá GOOGLE_API_KEY" && exit 1)
	@docker network inspect britlab_chatbot >/dev/null 2>&1 || docker network create britlab_chatbot
	$(COMPOSE) up -d --build
	@echo "\nListo: http://localhost:8090"

up-backoffice:
	@test -f .env || (echo "Falta .env: cp .env.example .env y completá GOOGLE_API_KEY" && exit 1)
	@test -f britlab.sql || (echo "Falta britlab.sql (dump de la base del panel)" && exit 1)
	@docker network inspect britlab_chatbot >/dev/null 2>&1 || docker network create britlab_chatbot
	docker compose --profile local up -d --build
	@echo "\nListo: el backoffice llega a la API por la red britlab_chatbot (sin puertos públicos)"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f api worker

ps:
	$(COMPOSE) ps

test:
	$(COMPOSE) run --rm --build --no-deps -e GOOGLE_API_KEY= api pytest -q

eval:
	@# Se vacían la caché de respuestas (para evaluar al modelo) y los contadores de rate limit.
	$(COMPOSE) exec redis sh -c "redis-cli --scan --pattern 'resp:*' | xargs -r redis-cli del > /dev/null; \
	  redis-cli --scan --pattern 'rl:*' | xargs -r redis-cli del > /dev/null"
	$(COMPOSE) exec api python -m evals.ejecutar

modelos:
	$(COMPOSE) exec api python -m app.herramientas.modelos

psql:
	$(COMPOSE) exec db psql -U postgres -d britlab

metricas:
	$(COMPOSE) exec db psql -U postgres -d britlab -c "SELECT * FROM chatbot.v_metricas_diarias ORDER BY dia DESC LIMIT 30"

sin-respuesta: pendientes

pendientes:
	$(COMPOSE) exec db psql -U postgres -d britlab -c "SELECT tipo, veces, left(pregunta, 70) AS pregunta, ultima_vez::date FROM chatbot.v_pendientes ORDER BY tipo, veces DESC, ultima_vez DESC LIMIT 50"

pendientes-csv:
	$(COMPOSE) exec -T db psql -U postgres -d britlab -c "\\copy (SELECT * FROM chatbot.v_pendientes ORDER BY tipo, veces DESC) TO STDOUT WITH CSV HEADER" > pendientes.csv
	@echo "Exportado a pendientes.csv"

reindexar:
	$(COMPOSE) exec db psql -U postgres -d britlab -c "NOTIFY chatbot_reindex, 'estudio'; NOTIFY chatbot_reindex, 'faq';"

reset-db:
	$(COMPOSE) down -v
	$(MAKE) up

up-eval:
	$(MAKE) up
	$(MAKE) eval
	