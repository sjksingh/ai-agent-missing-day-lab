-- Time of the last load that ran. It says nothing about a load that failed in between
{{ config(alias='data_freshness', engine='MergeTree()', order_by='company_id') }}
SELECT DISTINCT company_id, toDateTime('{{ var("as_of", "2027-01-01 06:00:00") }}') AS loaded_through
FROM {{ ref('v2_issue_events') }}
