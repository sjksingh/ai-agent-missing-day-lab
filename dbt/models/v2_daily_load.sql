-- Completeness, not freshness: what arrived against what was loaded, per day
{{ config(alias='daily_load', engine='MergeTree()', order_by='(company_id, day)') }}
SELECT r.company_id AS company_id, r.day AS day, r.n AS raw_events, c.n AS loaded_events, toInt64(r.n) - toInt64(c.n) AS missing_events
FROM (SELECT company_id, toDate(created_at) AS day, uniqExact(id) AS n FROM {{ source('events_v2', 'issue_events') }} GROUP BY company_id, day) AS r
LEFT JOIN (SELECT company_id, toDate(created_at) AS day, count() AS n FROM {{ ref('v2_issue_events') }} GROUP BY company_id, day) AS c
  ON c.company_id = r.company_id AND c.day = r.day
