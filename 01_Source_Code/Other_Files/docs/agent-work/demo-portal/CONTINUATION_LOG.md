# Demo portal · 31 December 2026

Base b400db1. A synchronous WSGI middleware selects the dedicated presentation database before Django loads the session and restores the original connection after the response. The cookie prefix only selects the database. Roles come from server-side profiles. The original administrator is never a portal identity.

Use the setup instructions in 02_Documentation/README.md. Run scripts/check_showcase.py with the site URL to verify all 26 accounts. Keep both databases migrated on future releases and repeat the role checks before adding any new department. For rollback set NIVARAN_DEMO_PORTAL=false and redeploy. The presentation data can remain in place.
