# Coding Standards

## 1. Architecture & Design Principles
- **Separation of Concerns**: Parsing, Extraction, Reconciliation, Database persistence, and Audit reporting must reside in distinct modules.
- **Pure Static Analysis**: Never execute or invoke container engines (Apptainer, Singularity, Docker) or shell subprocesses during parsing. Everything is strictly analyzed as text.
- **Portability**: Rely on Python 3.12+ standard library for core runtime (`sqlite3`, `re`, `csv`, `hashlib`, `dataclasses`, `pathlib`, `json`). Use `pytest` for test suites.
- **Immutability & Typing**: Use typed `@dataclass(frozen=True)` or explicit classes for intermediate entities. All public functions must include type annotations.

## 2. SQLite & Database Integrity
- Use parameterized SQL queries (`?`) unconditionally to prevent injection and escaping issues.
- Enforce foreign key constraints (`PRAGMA foreign_keys = ON;`).
- Schema definitions must include proper primary keys and indexes on foreign keys and frequently queried fields (`sample_name`, `barcode`, `run_id`).
- All inserts for a recovery run must occur within a single database transaction.

## 3. Determinism & Cryptography
- Audit reports must be deterministic: dictionaries must be sorted by key, floats formatted consistently, and lists sorted where appropriate.
- SHA-256 hashes must be calculated over the canonicalized UTF-8 JSON representation.

## 4. Error Handling & Edge Cases
- Degraded inputs (corrupted lines, unrecognized sections) must be logged and handled gracefully without crashing the whole recovery process.
- Ambiguous or partial data must receive lower confidence scores (`MEDIUM`, `INFERRED`), reserving `HIGH` for multi-source corroborated records.
