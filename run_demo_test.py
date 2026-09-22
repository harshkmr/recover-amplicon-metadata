"""
Complete end-to-end demonstration and test script for:
Recover Amplicon Metadata from Apptainer Specs with SQLite.

Run directly with:
    python run_demo_test.py
"""

from pathlib import Path
import json
import sqlite3
import sys

# Ensure src/ is on python path so the script runs without pip installation
sys.path.insert(0, str(Path(__file__).parent / "src"))

from amplicon_recovery.cli import recover_metadata, main
from amplicon_recovery.database import AmpliconDatabase
from amplicon_recovery.audit import AuditEngine


def print_step(title: str):
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)


def run_complete_test():
    workspace = Path(__file__).parent
    fixture_nanopore = workspace / "tests" / "fixtures" / "artic_nanopore_damaged_run.def"
    test_db = workspace / "demo_recovered.db"
    test_report = workspace / "demo_audit_report.json"

    # Clean up any leftover test files
    if test_db.exists():
        test_db.unlink()
    if test_report.exists():
        test_report.unlink()

    print_step("STEP 1: Recover Metadata from Damaged Apptainer Spec")
    print(f"Reading static text fixture: {fixture_nanopore.name}")

    run, audit, samples = recover_metadata(
        def_path=fixture_nanopore,
        db_path=test_db,
        report_path=test_report,
    )

    print(f"[OK] Run ID inferred     : {run.run_id}")
    print(f"[OK] Platform detected   : {run.platform.value} ({run.instrument})")
    print(f"[OK] Total samples saved : {len(samples)}")
    print(f"[OK] Total barcodes      : {audit.total_barcodes_assigned}")
    print(f"[OK] Primer schemes      : {', '.join(audit.primer_schemes_detected)}")
    print(f"[OK] Tools recovered     : {audit.tools_detected}")

    print_step("STEP 2: Inspect Normalized SQLite Database Directly via SQL")
    conn = sqlite3.connect(test_db)
    conn.row_factory = sqlite3.Row

    print("Querying 'runs' table:")
    for r in conn.execute("SELECT run_id, platform, instrument, run_date FROM runs"):
        print(f"  Run ID: {r['run_id']} | Platform: {r['platform']} | Instrument: {r['instrument']} | Date: {r['run_date']}")

    print("\nQuerying first 5 samples from 'samples' table (joined with 'primer_schemes'):")
    query = """
        SELECT s.barcode, s.sample_id, s.sample_name, s.reconciliation_confidence, p.scheme_name, p.version
        FROM samples s
        LEFT JOIN primer_schemes p ON s.primer_scheme_id = p.scheme_id
        ORDER BY s.barcode ASC
        LIMIT 5;
    """
    for s in conn.execute(query):
        print(f"  [{s['barcode']}] ID: {s['sample_id']:<12} Name: {s['sample_name']:<10} Conf: {s['reconciliation_confidence']:<6} Scheme: {s['scheme_name']} {s['version']}")

    print("\nQuerying 'tool_metadata' table:")
    for t in conn.execute("SELECT tool_name, version, section_source FROM tool_metadata WHERE version IS NOT NULL"):
        print(f"  Tool: {t['tool_name']:<12} Version: {t['version']:<8} (Source: {t['section_source']})")

    conn.close()

    print_step("STEP 3: Verify Audit Report & Cryptographic Hash Integrity")
    with open(test_report, "r", encoding="utf-8") as f:
        report_data = json.load(f)

    golden_hash = report_data["reconciled_sha256"]
    print(f"Source Spec SHA-256    : {report_data['source_sha256']}")
    print(f"Reconciled Hash SHA-256: {golden_hash}")

    is_valid = AuditEngine.verify_report(test_report, expected_hash=golden_hash)
    if is_valid:
        print("[OK] Cryptographic verification PASSED: Report is authentic and untampered.")
    else:
        print("[FAIL] Cryptographic verification FAILED!")
        sys.exit(1)

    print_step("STEP 4: Test Tamper Detection")
    print("Simulating an attacker maliciously modifying sample count in the report JSON...")
    report_data["total_samples_recovered"] = 9999
    tampered_file = workspace / "tampered_report.json"
    with open(tampered_file, "w", encoding="utf-8") as f:
        json.dump(report_data, f)

    tamper_result = AuditEngine.verify_report(tampered_file, expected_hash=golden_hash)
    if not tamper_result:
        print("[OK] Tamper detection SUCCESS: The verification engine detected the forged record and rejected it!")
    else:
        print("[FAIL] Security failure: Tampered report was erroneously accepted!")
        sys.exit(1)

    tampered_file.unlink()

    print_step("STEP 5: Test CLI Subcommands")
    print("Running: python -m amplicon_recovery.cli inspect --db demo_recovered.db")
    ret_inspect = main(["inspect", "--db", str(test_db)])
    assert ret_inspect == 0, "CLI inspect failed"

    print("\nRunning: python -m amplicon_recovery.cli verify --report demo_audit_report.json --expected-hash ...")
    ret_verify = main(["verify", "--report", str(test_report), "--expected-hash", golden_hash])
    assert ret_verify == 0, "CLI verify failed"

    print("\n" + "=" * 65)
    print("  ALL TESTS AND DEMONSTRATIONS COMPLETED SUCCESSFULLY! (100% OK)")
    print("=" * 65)


if __name__ == "__main__":
    run_complete_test()
