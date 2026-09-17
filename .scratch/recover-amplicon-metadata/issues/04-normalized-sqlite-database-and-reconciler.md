# 04 — Normalized SQLite Database Schema and Reconciliation Engine

**What to build:** An ACID-compliant relational SQLite database module (`database.py`) and a cross-referencing reconciliation engine (`reconciler.py`):
1. SQLite schema with tables `runs`, `primer_schemes`, `samples`, `tool_metadata`, and `audit_log` with indexes and foreign keys.
2. Reconciler that merges evidence from sample sheets, primer URLs, tool labels, and FASTQ patterns.
3. Calculates confidence levels (`HIGH`, `MEDIUM`, `INFERRED`) for each recovered sample based on multi-source corroboration.

**Blocked by:** 03 — Forensic Extractors for Sample Sheets, Tools, Primers, and FASTQ Evidence

**Status:** ready-for-agent

- [ ] SQLite database initializes schema with proper constraints and foreign keys.
- [ ] Reconciler correlates sample-sheet entries with detected primer schemes and tool metadata.
- [ ] Transactional batch insertion into SQLite with query helpers.
- [ ] Unit tests test database operations and reconciliation edge cases.
