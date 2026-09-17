# 05 — Deterministic Audit Reporting and SHA-256 Checksum Engine

**What to build:** An audit module (`audit.py`) that aggregates recovery statistics (total samples recovered, barcode coverage, scheme assignments, tool counts), produces structured audit reports (JSON and formatted human-readable summary), and calculates a canonical deterministic SHA-256 integrity checksum over the reconciled dataset.

**Blocked by:** 04 — Normalized SQLite Database Schema and Reconciliation Engine

**Status:** ready-for-agent

- [ ] Deterministic JSON report generation with key-sorting and reproducible formatting.
- [ ] SHA-256 checksum calculated over canonicalized recovered records.
- [ ] Audit log record saved directly into the SQLite database.
- [ ] Unit tests verify identical SHA-256 hash generation for identical input specs.
