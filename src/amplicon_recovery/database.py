from __future__ import annotations

from contextlib import contextmanager
import datetime
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Optional

from amplicon_recovery.models import (
    ExtractedPrimerScheme,
    ExtractedToolLabel,
    ReconciliationRecord,
    RunMetadata,
)


class AmpliconDatabase:
    """
    Manages normalized SQLite storage for recovered SARS-CoV-2 amplicon metadata.
    Enforces foreign keys, indexing, and transactional ACID consistency.
    """

    SCHEMA_SQL = """
    PRAGMA foreign_keys = ON;

    CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY,
        platform TEXT NOT NULL,
        instrument TEXT,
        run_date TEXT,
        spec_source_path TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS primer_schemes (
        scheme_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        scheme_name TEXT NOT NULL,
        version TEXT NOT NULL,
        bed_reference TEXT,
        reference_genome TEXT DEFAULT 'MN908947.3',
        UNIQUE (run_id, scheme_name, version),
        FOREIGN KEY (run_id) REFERENCES runs (run_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS samples (
        sample_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        sample_name TEXT NOT NULL,
        barcode TEXT NOT NULL,
        primer_scheme_id INTEGER,
        fastq_forward TEXT,
        fastq_reverse TEXT,
        reconciliation_confidence TEXT NOT NULL,
        notes TEXT,
        PRIMARY KEY (sample_id, run_id),
        FOREIGN KEY (run_id) REFERENCES runs (run_id) ON DELETE CASCADE,
        FOREIGN KEY (primer_scheme_id) REFERENCES primer_schemes (scheme_id)
    );

    CREATE TABLE IF NOT EXISTS tool_metadata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        tool_name TEXT NOT NULL,
        version TEXT,
        label_key TEXT,
        label_value TEXT,
        section_source TEXT,
        UNIQUE (run_id, tool_name, label_key),
        FOREIGN KEY (run_id) REFERENCES runs (run_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS audit_log (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        source_sha256 TEXT NOT NULL,
        report_sha256 TEXT NOT NULL,
        samples_recovered INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (run_id) REFERENCES runs (run_id) ON DELETE CASCADE
    );

    CREATE INDEX IF NOT EXISTS idx_samples_run ON samples(run_id);
    CREATE INDEX IF NOT EXISTS idx_samples_barcode ON samples(barcode);
    CREATE INDEX IF NOT EXISTS idx_samples_sample_name ON samples(sample_name);
    CREATE INDEX IF NOT EXISTS idx_samples_scheme ON samples(primer_scheme_id);
    CREATE INDEX IF NOT EXISTS idx_tool_run ON tool_metadata(run_id);
    """

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(self.SCHEMA_SQL)

    def save_run_data(
        self,
        run: RunMetadata,
        schemes: list[ExtractedPrimerScheme],
        samples: list[ReconciliationRecord],
        tools: list[ExtractedToolLabel],
        source_sha256: str,
        report_sha256: str,
    ) -> None:
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        with self._connect() as conn:
            # 1. Upsert Run without triggering ON DELETE CASCADE
            conn.execute(
                """
                INSERT INTO runs (run_id, platform, instrument, run_date, spec_source_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    platform = excluded.platform,
                    instrument = excluded.instrument,
                    run_date = excluded.run_date,
                    spec_source_path = excluded.spec_source_path
                """,
                (run.run_id, run.platform.value, run.instrument, run.run_date, run.spec_source_path, now_iso),
            )

            # 2. Upsert Primer Schemes idempotently
            scheme_id_map: dict[str, int] = {}
            for s in schemes:
                conn.execute(
                    """
                    INSERT INTO primer_schemes (run_id, scheme_name, version, bed_reference, reference_genome)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(run_id, scheme_name, version) DO UPDATE SET
                        bed_reference = excluded.bed_reference,
                        reference_genome = excluded.reference_genome
                    """,
                    (run.run_id, s.scheme_name, s.version, s.bed_reference, s.reference_genome),
                )
                row = conn.execute(
                    """
                    SELECT scheme_id FROM primer_schemes
                    WHERE run_id = ? AND scheme_name = ? AND version = ?
                    """,
                    (run.run_id, s.scheme_name, s.version),
                ).fetchone()
                scheme_id = row["scheme_id"]
                scheme_id_map[s.version] = scheme_id
                scheme_id_map[s.scheme_name] = scheme_id

            default_scheme_id = list(scheme_id_map.values())[0] if scheme_id_map else None

            # 3. Upsert Samples
            for smp in samples:
                sid = default_scheme_id
                for k, v in scheme_id_map.items():
                    if k.lower() in smp.primer_scheme.lower():
                        sid = v
                        break

                conn.execute(
                    """
                    INSERT INTO samples (
                        sample_id, run_id, sample_name, barcode, primer_scheme_id,
                        fastq_forward, fastq_reverse, reconciliation_confidence, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(sample_id, run_id) DO UPDATE SET
                        sample_name = excluded.sample_name,
                        barcode = excluded.barcode,
                        primer_scheme_id = excluded.primer_scheme_id,
                        fastq_forward = excluded.fastq_forward,
                        fastq_reverse = excluded.fastq_reverse,
                        reconciliation_confidence = excluded.reconciliation_confidence,
                        notes = excluded.notes
                    """,
                    (
                        smp.sample_id,
                        run.run_id,
                        smp.sample_name,
                        smp.barcode,
                        sid,
                        smp.fastq_forward,
                        smp.fastq_reverse,
                        smp.confidence.value,
                        smp.notes,
                    ),
                )

            # 4. Upsert Tool Metadata idempotently
            for t in tools:
                conn.execute(
                    """
                    INSERT INTO tool_metadata (run_id, tool_name, version, label_key, label_value, section_source)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(run_id, tool_name, label_key) DO UPDATE SET
                        version = excluded.version,
                        label_value = excluded.label_value,
                        section_source = excluded.section_source
                    """,
                    (run.run_id, t.tool_name, t.version, t.key, t.value, t.section),
                )

            # 5. Append-only Audit Log
            conn.execute(
                """
                INSERT INTO audit_log (run_id, source_sha256, report_sha256, samples_recovered, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run.run_id, source_sha256, report_sha256, len(samples), now_iso),
            )

    def get_run(self, run_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            return dict(row) if row else None

    def get_samples(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*, 
                       s.fastq_forward as fastq_r1,
                       s.fastq_reverse as fastq_r2,
                       s.reconciliation_confidence as confidence,
                       p.scheme_name, 
                       p.version as scheme_version
                FROM samples s
                LEFT JOIN primer_schemes p ON s.primer_scheme_id = p.scheme_id
                WHERE s.run_id = ?
                ORDER BY s.barcode ASC
                """,
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_tools(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tool_metadata WHERE run_id = ? ORDER BY tool_name ASC",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_schemes(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM primer_schemes WHERE run_id = ? ORDER BY scheme_name ASC",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_audit_log(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log WHERE run_id = ? ORDER BY log_id ASC",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_summary_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total_runs = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            total_samples = conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
            total_schemes = conn.execute("SELECT COUNT(*) FROM primer_schemes").fetchone()[0]
            total_tools = conn.execute("SELECT COUNT(*) FROM tool_metadata").fetchone()[0]
            return {
                "total_runs": total_runs,
                "total_samples": total_samples,
                "total_schemes": total_schemes,
                "total_tools": total_tools,
            }
