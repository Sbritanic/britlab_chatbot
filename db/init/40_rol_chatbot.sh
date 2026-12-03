#!/bin/sh
# Solo entorno local. En producción el DBA crea este rol (ver docs/produccion.md).
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "CREATE ROLE chatbot_app LOGIN PASSWORD '${CHATBOT_DB_PASSWORD}';"
