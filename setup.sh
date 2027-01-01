#!/usr/bin/env bash
# Builds the lab from empty: passwords, Python packages, 500,000 made-up events, dbt tables with one day lost, three Cubes.
# No AI, no cost. Remove everything: docker compose down -v; rm -rf .env .venv
set -euo pipefail; cd "$(dirname "$0")"
if [ ! -f .env ]; then umask 077
  for v in CH_ADMIN_PASSWORD CH_DBT_PASSWORD CH_CUBE_PASSWORD CH_AGENT_PASSWORD CUBEJS_API_SECRET ACME_SQL_PASSWORD GLOBEX_SQL_PASSWORD NOCOMPANY_SQL_PASSWORD; do echo "$v=$(openssl rand -hex 16)"; done > .env; umask 022; fi
set -a; . ./.env; set +a
[ -x .venv/bin/dbt ] || { "${PYTHON:-python3}" -m venv .venv; .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt; }
docker compose up -d --wait clickhouse 2>&1 | tail -1
CH() { docker compose exec -T -e CLICKHOUSE_PASSWORD="$CH_ADMIN_PASSWORD" clickhouse sh -c 'exec clickhouse-client --password "$CLICKHOUSE_PASSWORD" --multiquery "$@"' x "$@"; }
.venv/bin/python lab/data.py
CH <<SQL
CREATE DATABASE IF NOT EXISTS events_v2; CREATE DATABASE IF NOT EXISTS mart_b;
DROP TABLE IF EXISTS events_v2.issue_events SYNC;
CREATE TABLE events_v2.issue_events (id UInt32, company_id UInt32, area LowCardinality(String), severity LowCardinality(String), points Int32, created_at DateTime)
ENGINE=MergeTree PARTITION BY toYYYYMM(created_at) ORDER BY (company_id, created_at, id);
CREATE USER OR REPLACE dbt_lab IDENTIFIED BY '$CH_DBT_PASSWORD'; CREATE USER OR REPLACE cube_reader IDENTIFIED BY '$CH_CUBE_PASSWORD' SETTINGS readonly=1, max_execution_time=30;
CREATE USER OR REPLACE vb_reader IDENTIFIED BY '$CH_AGENT_PASSWORD' SETTINGS readonly=1, max_execution_time=30;
CREATE USER OR REPLACE vb_fresh_reader IDENTIFIED BY '$CH_AGENT_PASSWORD' SETTINGS readonly=1, max_execution_time=30;
CREATE USER OR REPLACE vb_days_reader IDENTIFIED BY '$CH_AGENT_PASSWORD' SETTINGS readonly=1, max_execution_time=30;
GRANT SELECT ON events_v2.issue_events TO dbt_lab; GRANT SELECT ON mart_b.* TO cube_reader;
GRANT SELECT, INSERT, CREATE TABLE, CREATE VIEW, DROP TABLE, DROP VIEW, ALTER, TRUNCATE ON mart_b.* TO dbt_lab;
GRANT SELECT ON mart_b.issue_events TO vb_reader, vb_fresh_reader, vb_days_reader;
GRANT SELECT ON mart_b.data_freshness TO vb_fresh_reader; GRANT SELECT ON mart_b.daily_load TO vb_days_reader;
CREATE ROW POLICY OR REPLACE company ON mart_b.issue_events USING company_id=1 TO vb_reader, vb_fresh_reader, vb_days_reader;
CREATE ROW POLICY OR REPLACE company ON mart_b.data_freshness USING company_id=1 TO vb_fresh_reader;
CREATE ROW POLICY OR REPLACE company ON mart_b.daily_load USING company_id=1 TO vb_days_reader;
CREATE ROW POLICY OR REPLACE everyone ON mart_b.issue_events USING 1 TO dbt_lab, cube_reader, default;
CREATE ROW POLICY OR REPLACE everyone ON mart_b.data_freshness USING 1 TO dbt_lab, cube_reader, default;
CREATE ROW POLICY OR REPLACE everyone ON mart_b.daily_load USING 1 TO dbt_lab, cube_reader, default;
SQL
CH -q "INSERT INTO events_v2.issue_events FORMAT CSV" < lab/.out/events.csv
# The failed night: the model leaves out 15 December. `run` then `test`, because `build` skips tables after a failed test
export DBT_PROFILES_DIR="$PWD/dbt" DO_NOT_TRACK=1; V="{lost_day: '2026-12-15'}"
.venv/bin/dbt run --project-dir dbt --no-use-colors --vars "$V" > lab/.out/dbt-run.txt || { tail -20 lab/.out/dbt-run.txt; exit 1; }
.venv/bin/dbt test --project-dir dbt --no-use-colors --vars "$V" > lab/.out/dbt-test.txt || true   # one test must fail: that is the point
grep -E "[0-9] of [0-9] (PASS|FAIL)" lab/.out/dbt-test.txt | cut -c11-100
docker compose up -d --wait 2>&1 | tail -1
