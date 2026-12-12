# Platform runbook (sample, made up)

## payments-api latency
Check the last deploy first. If latency rose within 15 minutes of a deploy, roll back to the previous version with the release pipeline (needs on-call lead approval for payments). Check the npci-gateway dashboard for upstream errors.

## core-db disk full
Never delete data files. Check archive log growth and the last successful backup. Run the archive-log backup job, then purge archived logs older than 2 days with the DBA script. A P1 on core-db needs the DBA lead's approval before any purge.

## mobile-app stale assets
Purge the CDN cache for the changed asset paths only. Full cache purge is not allowed during business hours.
