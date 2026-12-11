# Persistent state

SQLite uses WAL and foreign keys. Each successful command writes one runtime event inside the same transaction as its domain changes. The audit process appends a deterministic digest to its ordered event chain without storing request bodies.

The storage process creates a consistent SQLite backup and checks its integrity before atomically replacing `latest.snapshot`. Copy it outside the active volume before removing the volume. Restore to a separate database while the service is stopped, open the copy and run `PRAGMA integrity_check` before switching the configured path.

Schema initialization applies the root domain schema once. Ordered migration files are named by their intended application order and are applied under a write lock.

The briefing migration stores the hotline ledger, period state, frozen issue snapshots and published columns separately. `briefing_issues.snapshot` and `briefing_columns` preserve the exact column names/counts issued for a period; later late tickets are assigned to the next `briefing_periods` row and never mutate an existing issue. Indexes on `hotline_calls(period_no, sequence/street/need)` keep current-period column reads independent of the size of older periods.
