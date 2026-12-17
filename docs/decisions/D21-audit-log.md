# D21. Audit log of member-data access, and least privilege

- **Status:** required, because the SC proposal promises it. The log, its hash chain and the officers' view in SC Settings are built. Open: the production database permissions (`ops/README.md`, Before production).

## What holds

- **Every view of member information is recorded,** by anyone in any role: who, what record or list, when, and from where (the IP address, app, device or browser, and the sign-in session).
- **Append-only:** the app's database user gets INSERT and SELECT on the audit table, never UPDATE or DELETE. Each entry is hash-chained to the one before, so later tampering is detectable. The log is copied off the server nightly with the backups.
- **Monthly review** (owner, 2026-12-15): the Secretary reviews the log every month in SC Settings and brings any concerns to that month's SC meeting. The log records from the Members app's first day.
- **Reading it:** SC Settings has one **Open the audit log** button. It opens on **Changes**, with a **Filters** button that works like the Membership tab's: Changes, Views, Check-ins and Role changes. Changes is everything that isn't a view or a check-in, so a new kind of entry is never hidden. Filtering happens on the server, so "the latest 100" means the latest 100 of that kind. Each entry reads as a sentence ("Linda Park opened Robert Hennessey's record"). Reading the log is itself logged. A new viewing action goes in `AUDIT_VIEWS`.
- **Least privilege by role:** a greeter sees names and status only; full records only for roles that need them. Access ends the day a term ends.

## Why

- **No approximate location** (owner, 2026-12-15): a city looked up from the IP is unreliable with VPNs. The IP is kept for incidents, and an officer can look one up by hand. The club isn't subject to GDPR, so logging IPs is fine.

## Where it applies

`AuditEntry` and `util.audit`; `audit_log`, `AUDIT_VIEWS`, `AUDIT_CHECKINS` and `_audit_text` in `server/club/sc_views/audit.py`; `loadAudit` in `sc/js/settings.js`; `AuditLockTests` and `SCJobsAndAuditTests` in `server/club/tests/`.
