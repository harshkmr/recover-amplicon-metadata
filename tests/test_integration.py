from pathlib import Path
import pytest

from amplicon_recovery.cli import main, recover_metadata
from amplicon_recovery.database import AmpliconDatabase
from amplicon_recovery.models import ConfidenceLevel, Platform

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_artic_nanopore_damaged_run_recovery(tmp_path):
    def_file = FIXTURES_DIR / "artic_nanopore_damaged_run.def"
    db_file = tmp_path / "nanopore_recovered.db"
    report_file = tmp_path / "nanopore_report.json"

    run, audit, samples = recover_metadata(
        def_path=def_file,
        db_path=db_file,
        report_path=report_file,
    )

    # 1. Verify Run Info
    assert run.run_id == "NANO_COV2_20230815_RUN01"
    assert run.platform == Platform.NANOPORE
    assert run.run_date == "2023-08-15"
    assert "GridION" in (run.instrument or "")

    # 2. Verify Sample Count and Barcodes
    assert len(samples) == 24
    assert audit.total_samples_recovered == 24
    assert audit.total_barcodes_assigned == 24

    expected_barcodes = {f"barcode{i:02d}" for i in range(1, 25)}
    recovered_barcodes = {s.barcode for s in samples}
    assert recovered_barcodes == expected_barcodes

    # 3. Verify Confidence
    # All 24 samples were present in manifest AND processed in loop -> HIGH
    for s in samples:
        assert s.confidence == ConfidenceLevel.HIGH
        assert s.fastq_r1 is not None
        assert s.barcode in s.fastq_r1

    # 4. Verify Primer Scheme
    assert any("V4.1" in sc for sc in audit.primer_schemes_detected)

    # 5. Verify Tool Metadata
    assert audit.tools_detected.get("Medaka") == "1.8.0"
    assert audit.tools_detected.get("Pangolin") == "4.3.1"
    assert audit.tools_detected.get("ARTIC") == "1.2.3"

    # 6. Verify Database Persistence
    db = AmpliconDatabase(db_file)
    db_samples = db.get_samples(run.run_id)
    assert len(db_samples) == 24
    assert db_samples[0]["barcode"] == "barcode01"
    assert db_samples[0]["sample_id"] == "COV-WA-001"

    # 7. Verify Audit Hash Stability
    # Re-running on same fixture produces identical hash
    _, audit_rerun, _ = recover_metadata(
        def_path=def_file,
        db_path=tmp_path / "rerun.db",
        report_path=tmp_path / "rerun_report.json",
    )
    assert audit.reconciled_sha256 == audit_rerun.reconciled_sha256
    assert len(audit.reconciled_sha256) == 64


def test_illumina_paired_run_recovery(tmp_path):
    def_file = FIXTURES_DIR / "illumina_paired_run.def"
    db_file = tmp_path / "illumina_recovered.db"
    report_file = tmp_path / "illumina_report.json"

    run, audit, samples = recover_metadata(
        def_path=def_file,
        db_path=db_file,
        report_path=report_file,
    )

    assert run.run_id == "ILMN_COV2_20230620_PE12"
    assert run.platform == Platform.ILLUMINA
    assert len(samples) == 12

    # Check that paired reads were matched for IL-01, IL-02, IL-03
    s1 = next(s for s in samples if s.sample_id == "IL-01")
    assert s1.fastq_r1 is not None and "R1" in s1.fastq_r1
    assert s1.fastq_r2 is not None and "R2" in s1.fastq_r2
    assert s1.confidence == ConfidenceLevel.HIGH

    # Primer scheme check
    assert any("V3" in sc for sc in audit.primer_schemes_detected)

    # Tool checks
    assert audit.tools_detected.get("BWA") == "0.7.17"
    assert audit.tools_detected.get("iVar") == "1.3.1"


def test_corrupted_fragmented_run_recovery(tmp_path):
    def_file = FIXTURES_DIR / "corrupted_fragmented_run.def"
    db_file = tmp_path / "frag_recovered.db"
    report_file = tmp_path / "frag_report.json"

    run, audit, samples = recover_metadata(
        def_path=def_file,
        db_path=db_file,
        report_path=report_file,
    )

    # Should recover 3 samples from table + 2 extra uncataloged barcodes from loop = 5 samples
    assert len(samples) == 5
    inferred = [s for s in samples if s.confidence == ConfidenceLevel.INFERRED]
    assert len(inferred) == 2  # barcode04 and barcode05
    assert any("Midnight" in sc for sc in audit.primer_schemes_detected)


def test_cli_execution_lifecycle(tmp_path, capsys):
    def_file = FIXTURES_DIR / "artic_nanopore_damaged_run.def"
    db_file = tmp_path / "cli_test.db"
    report_file = tmp_path / "cli_report.json"

    # 1. CLI recover
    ret = main(["recover", "--def", str(def_file), "--db", str(db_file), "--report", str(report_file)])
    assert ret == 0
    assert db_file.exists()
    assert report_file.exists()

    # 2. CLI inspect
    captured = capsys.readouterr()
    ret_insp = main(["inspect", "--db", str(db_file), "--run-id", "NANO_COV2_20230815_RUN01"])
    assert ret_insp == 0
    insp_out = capsys.readouterr().out
    assert "Total Samples : 24" in insp_out
    assert "COV-WA-001" in insp_out

    # 3. CLI verify
    import json
    with open(report_file) as f:
        rep_data = json.load(f)
    valid_hash = rep_data["reconciled_sha256"]

    ret_verify_good = main(["verify", "--report", str(report_file), "--expected-hash", valid_hash])
    assert ret_verify_good == 0

    ret_verify_bad = main(["verify", "--report", str(report_file), "--expected-hash", "0000000000000000"])
    assert ret_verify_bad == 1
