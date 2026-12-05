#!/bin/sh
# Sourced by the official PostgreSQL entrypoint on first initialization.
# psql reads the password from the environment, keeping it out of argv.
psql --username postgres --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv app_password APP_DB_PASSWORD
CREATE ROLE cloudsentinel_app LOGIN PASSWORD :'app_password';
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO cloudsentinel_app;
SQL
