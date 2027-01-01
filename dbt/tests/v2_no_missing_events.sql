-- Clean is not the same as complete: every raw event must be in the table people and agents read
SELECT id FROM {{ source('events_v2', 'issue_events') }}
WHERE id NOT IN (SELECT id FROM {{ ref('v2_issue_events') }})
