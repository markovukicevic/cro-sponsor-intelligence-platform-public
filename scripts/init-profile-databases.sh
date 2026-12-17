#!/bin/sh
set -eu

# PostgreSQL runs this script only when initializing an empty data volume.
psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 <<'SQL'
\getenv cardio_password CRO_CARDIO_DB_PASSWORD
\getenv diabetes_password CRO_DIABETES_DB_PASSWORD
CREATE ROLE sponsor_cardiovascular LOGIN PASSWORD :'cardio_password';
CREATE ROLE sponsor_diabetes LOGIN PASSWORD :'diabetes_password';
ALTER DATABASE sponsor_intelligence OWNER TO sponsor_cardiovascular;
CREATE DATABASE sponsor_intelligence_diabetes OWNER sponsor_diabetes;
REVOKE CONNECT ON DATABASE sponsor_intelligence FROM PUBLIC;
REVOKE CONNECT ON DATABASE sponsor_intelligence_diabetes FROM PUBLIC;
GRANT CONNECT ON DATABASE sponsor_intelligence TO sponsor_cardiovascular;
GRANT CONNECT ON DATABASE sponsor_intelligence_diabetes TO sponsor_diabetes;
SQL
