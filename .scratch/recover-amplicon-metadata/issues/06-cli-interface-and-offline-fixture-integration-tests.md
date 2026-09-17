# 06 — CLI Interface and Comprehensive Integration Test Suite

**What to build:**
1. A rich CLI interface (`cli.py`) supporting subcommands:
   - `recover`: Run full static extraction, reconciliation, SQLite storage, and audit report generation.
   - `inspect`: Display tables, run stats, sample counts, and scheme information from an existing SQLite database.
   - `verify`: Validate an audit report against an expected SHA-256 hash.
2. Realistic offline test fixtures in `tests/fixtures/`:
   - `artic_nanopore_damaged_run.def`: 24-sample Nanopore run with ARTIC v4.1, embedded heredoc, Medaka/Pangolin labels.
   - `illumina_paired_run.def`: Paired-end Illumina run with ARTIC v3, custom sample sheet, `_R1`/`_R2` reads.
   - `corrupted_fragmented_run.def`: Broken headers, partial inline fragments.
3. End-to-end integration tests verifying recovered counts, barcode assignments, scheme versions, and audit report hashes.

**Blocked by:** 05 — Deterministic Audit Reporting and SHA-256 Checksum Engine

**Status:** ready-for-agent

- [ ] CLI executes `recover`, `inspect`, and `verify` with clean stdout/stderr and exit codes.
- [ ] Offline fixtures model authentic SARS-CoV-2 amplicon Apptainer specs.
- [ ] End-to-end tests verify 100% accurate recovery on test fixtures.
- [ ] Golden hash verification test ensures repeatable audit hashes.
