-- The table as the nightly loads left it. as_of: dbt stopped at that moment. lost_day: the load of that day failed, the next ones ran.
{{ config(alias='issue_events', engine='MergeTree()', partition_by='toYYYYMM(created_at)', order_by='(company_id, created_at, id)') }}
SELECT id, company_id, area, severity, points, created_at
FROM {{ source('events_v2', 'issue_events') }}
WHERE created_at < toDateTime('{{ var("as_of", "2027-01-01 06:00:00") }}')
{% if var('lost_day', none) %}AND toDate(created_at) != toDate('{{ var("lost_day") }}'){% endif %}
