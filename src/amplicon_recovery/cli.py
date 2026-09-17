from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional

from amplicon_recovery.audit import AuditEngine
from amplicon_recovery.database import AmpliconDatabase
from amplicon_recovery.extractors.fastq import FastqEvidenceExtractor
from amplicon_recovery.extractors.labels import ToolLabelExtractor
from amplicon_recovery.extractors.primers import PrimerSchemeExtractor
from amplicon_recovery.extractors.samplesheet import SampleSheetExtractor
from amplicon_recovery.models import AuditSummary, ReconciliationRecord, RunMetadata
from amplicon_recovery.parser import ApptainerParser
from amplicon_recovery.reconciler import ReconciliationEngine


def recover_metadata(
    def_path: str | Path,
    db_path: str | Path,
    report_path: Optional[str | Path] = None,
) -> tuple[RunMetadata, AuditSummary, list[ReconciliationRecord]]:
    """
    Main forensic orchestration function.
    Statically parses the Apptainer spec, extracts all evidence, reconciles
    entities, populates normalized SQLite database, and creates an audit report.
    """
    def_file = Path(def_path)
    if not def_file.exists():
        raise FileNotFoundError(f"Apptainer definition file not found: {def_file}")

    # 1. Parse text statically
    spec = ApptainerParser.parse_file(def_file)

    # 2. Extract forensic clues
    raw_samples = SampleSheetExtractor.extract(spec)
    tools = ToolLabelExtractor.extract(spec)
    schemes = PrimerSchemeExtractor.extract(spec)
    fastq_evidence = FastqEvidenceExtractor.extract(spec)

    # 3. Reconcile evidence
    run, reconciled_samples = ReconciliationEngine.reconcile(
        spec_name=def_file.name,
        raw_text=spec.raw_content,
        samples=raw_samples,
        schemes=schemes,
        tools=tools,
        fastq_evidence=fastq_evidence,
    )

    # 4. Generate audit summary and deterministic SHA-256 hash
    audit = AuditEngine.generate_audit(
        spec=spec,
        run=run,
        schemes=schemes,
        samples=reconciled_samples,
        tools=tools,
    )

    # 5. Save to normalized SQLite database
    db = AmpliconDatabase(db_path)
    db.init_schema()
    db.save_run_data(
        run=run,
        schemes=schemes,
        samples=reconciled_samples,
        tools=tools,
        source_sha256=audit.source_sha256,
        report_sha256=audit.reconciled_sha256,
    )

    # 6. Save JSON audit report if requested
    if report_path:
        AuditEngine.save_json_report(audit, report_path)

    return run, audit, reconciled_samples


def inspect_db(db_path: str | Path, run_id: Optional[str] = None) -> None:
    db = AmpliconDatabase(db_path)
    if not Path(db_path).exists():
        print(f"Error: Database file does not exist: {db_path}", file=sys.stderr)
        return

    stats = db.get_summary_stats()
    print("=" * 60)
    print(f"SQLITE DATABASE INSPECTION: {db_path}")
    print(f"  Total Runs    : {stats['total_runs']}")
    print(f"  Total Samples : {stats['total_samples']}")
    print(f"  Primer Schemes: {stats['total_schemes']}")
    print(f"  Tool Metadata : {stats['total_tools']}")
    print("=" * 60)

    if run_id:
        run = db.get_run(run_id)
        if not run:
            print(f"No run found with ID: {run_id}", file=sys.stderr)
            return

        print(f"\nRun: {run['run_id']} | Platform: {run['platform']} | Instrument: {run['instrument']}")
        print(f"Date: {run['run_date']} | Source: {run['spec_source_path']}")

        samples = db.get_samples(run_id)
        print(f"\nRecovered Samples ({len(samples)}):")
        print(f"{'Barcode':<12} {'Sample ID':<15} {'Sample Name':<15} {'Confidence':<12} {'Scheme':<15}")
        print("-" * 70)
        for s in samples:
            scheme = s.get("scheme_version") or s.get("scheme_name") or "Unknown"
            print(f"{s['barcode']:<12} {s['sample_id']:<15} {s['sample_name']:<15} {s['confidence']:<12} {scheme:<15}")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="amplicon-recover",
        description="Recover SARS-CoV-2 amplicon run metadata from Apptainer specs into SQLite.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand: recover
    recover_p = subparsers.add_parser("recover", help="Recover metadata from an Apptainer .def file")
    recover_p.add_argument("--def", dest="def_file", required=True, help="Path to Apptainer .def file")
    recover_p.add_argument("--db", dest="db_file", default="recovered_amplicon.db", help="Target SQLite DB path")
    recover_p.add_argument("--report", dest="report_file", default="audit_report.json", help="Target audit report JSON")
    recover_p.add_argument("--quiet", action="store_true", help="Suppress human-readable stdout summary")

    # Subcommand: inspect
    inspect_p = subparsers.add_parser("inspect", help="Inspect a recovered SQLite database")
    inspect_p.add_argument("--db", dest="db_file", required=True, help="Path to SQLite database")
    inspect_p.add_argument("--run-id", dest="run_id", help="Filter inspection by run ID")

    # Subcommand: verify
    verify_p = subparsers.add_parser("verify", help="Verify an audit report against an expected SHA-256 hash")
    verify_p.add_argument("--report", dest="report_file", required=True, help="Path to audit report JSON")
    verify_p.add_argument("--expected-hash", dest="expected_hash", required=True, help="Expected SHA-256 hash")

    args = parser.parse_args(argv)

    if args.command == "recover":
        run, audit, samples = recover_metadata(
            def_path=args.def_file,
            db_path=args.db_file,
            report_path=args.report_file,
        )
        if not args.quiet:
            print(AuditEngine.format_text_summary(audit))
            print(f"\n[OK] Metadata successfully reconciled into SQLite: {args.db_file}")
            print(f"[OK] Audit report written to: {args.report_file}")
        return 0

    elif args.command == "inspect":
        inspect_db(args.db_file, run_id=args.run_id)
        return 0

    elif args.command == "verify":
        valid = AuditEngine.verify_report(args.report_file, args.expected_hash)
        if valid:
            print(f"[OK] Checksum verification PASSED: {args.expected_hash}")
            return 0
        else:
            print(f"[ERROR] Checksum verification FAILED for: {args.report_file}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
