from amplicon_recovery.audit import AuditEngine
from amplicon_recovery.models import (
    ConfidenceLevel,
    ExtractedPrimerScheme,
    ExtractedToolLabel,
    Platform,
    ReconciliationRecord,
    RunMetadata,
)
from amplicon_recovery.parser import ApptainerParser


SPEC_TEXT = """Bootstrap: docker
From: ubuntu:20.04
%labels
    Tool_ARTIC 1.2.1
"""


def test_audit_engine_determinism(tmp_path):
    spec = ApptainerParser.parse_text(SPEC_TEXT, source_name="run.def")
    run = RunMetadata(
        run_id="RUN_001",
        platform=Platform.NANOPORE,
        instrument="MinION",
        run_date="2023-01-01",
        spec_source_path="run.def",
    )
    schemes = [
        ExtractedPrimerScheme(
            scheme_name="ARTIC",
            version="V4.1",
            bed_reference="artic.bed",
        )
    ]
    samples = [
        ReconciliationRecord(
            sample_id="SAM01",
            sample_name="Sample 1",
            barcode="barcode01",
            primer_scheme="ARTIC V4.1",
            confidence=ConfidenceLevel.HIGH,
        ),
        ReconciliationRecord(
            sample_id="SAM02",
            sample_name="Sample 2",
            barcode="barcode02",
            primer_scheme="ARTIC V4.1",
            confidence=ConfidenceLevel.MEDIUM,
        ),
    ]
    tools = [
        ExtractedToolLabel(
            key="Tool_ARTIC",
            value="1.2.1",
            tool_name="ARTIC",
            version="1.2.1",
        )
    ]

    # Generate twice to verify strict determinism of reconciled_sha256
    audit1 = AuditEngine.generate_audit(spec, run, schemes, samples, tools)
    audit2 = AuditEngine.generate_audit(spec, run, schemes, samples, tools)

    assert audit1.source_sha256 == audit2.source_sha256
    assert audit1.reconciled_sha256 == audit2.reconciled_sha256
    assert len(audit1.reconciled_sha256) == 64
    assert audit1.total_samples_recovered == 2
    assert audit1.total_barcodes_assigned == 2

    # Test report export and verification
    report_file = tmp_path / "audit_report.json"
    AuditEngine.save_json_report(audit1, report_file)
    assert report_file.exists()

    verified = AuditEngine.verify_report(report_file, expected_hash=audit1.reconciled_sha256)
    assert verified is True

    # Test Markdown formatting
    md = AuditEngine.format_text_summary(audit1)
    assert "RUN_001" in md
    assert audit1.reconciled_sha256 in md


def test_audit_report_tamper_detection(tmp_path):
    import json
    spec = ApptainerParser.parse_text(SPEC_TEXT, source_name="run.def")
    run = RunMetadata(run_id="RUN_002", platform=Platform.NANOPORE)
    audit = AuditEngine.generate_audit(spec, run, [], [], [])

    report_file = tmp_path / "tamper_test.json"
    AuditEngine.save_json_report(audit, report_file)

    # Valid report verifies
    assert AuditEngine.verify_report(report_file, audit.reconciled_sha256) is True

    # Tamper with the report content without updating the hash
    with open(report_file, "r") as f:
        data = json.load(f)
    data["total_samples_recovered"] = 9999  # tampering
    with open(report_file, "w") as f:
        json.dump(data, f)

    # Must fail because recalculated cryptographic hash does not match payload!
    assert AuditEngine.verify_report(report_file, audit.reconciled_sha256) is False


def test_audit_hash_is_stable_across_os_paths():
    win_spec = ApptainerParser.parse_text(SPEC_TEXT, source_name=r"C:\lab\tests\fixtures\run.def")
    posix_spec = ApptainerParser.parse_text(SPEC_TEXT, source_name="/home/lab/tests/fixtures/run.def")
    rel_spec = ApptainerParser.parse_text(SPEC_TEXT, source_name="run.def")
    run = RunMetadata(run_id="RUN_OS_01", platform=Platform.NANOPORE)

    a_win = AuditEngine.generate_audit(win_spec, run, [], [], [])
    a_posix = AuditEngine.generate_audit(posix_spec, run, [], [], [])
    a_rel = AuditEngine.generate_audit(rel_spec, run, [], [], [])

    assert a_win.source_spec_file == "run.def"
    assert a_posix.source_spec_file == "run.def"
    assert a_win.reconciled_sha256 == a_posix.reconciled_sha256 == a_rel.reconciled_sha256


def test_audit_detects_swapped_barcodes_and_sample_edits(tmp_path):
    import json

    spec = ApptainerParser.parse_text(SPEC_TEXT, source_name="run.def")
    run = RunMetadata(run_id="RUN_SWAP_01", platform=Platform.NANOPORE)
    samples = [
        ReconciliationRecord(
            sample_id="SAM01",
            sample_name="Sample 1",
            barcode="barcode01",
            primer_scheme="ARTIC V4.1",
            fastq_forward="/fastqs/barcode01.fastq.gz",
            confidence=ConfidenceLevel.HIGH,
        ),
        ReconciliationRecord(
            sample_id="SAM02",
            sample_name="Sample 2",
            barcode="barcode02",
            primer_scheme="ARTIC V4.1",
            fastq_forward="/fastqs/barcode02.fastq.gz",
            confidence=ConfidenceLevel.HIGH,
        ),
    ]
    audit = AuditEngine.generate_audit(spec, run, [], samples, [])
    report_file = tmp_path / "swap_report.json"
    AuditEngine.save_json_report(audit, report_file)

    assert AuditEngine.verify_report(report_file, audit.reconciled_sha256) is True

    # 1. Swapping barcode01 <-> barcode02 must fail verification even though counts match
    data = json.loads(report_file.read_text(encoding="utf-8"))
    data["sample_records"][0]["barcode"], data["sample_records"][1]["barcode"] = (
        data["sample_records"][1]["barcode"],
        data["sample_records"][0]["barcode"],
    )
    report_file.write_text(json.dumps(data), encoding="utf-8")
    assert AuditEngine.verify_report(report_file, audit.reconciled_sha256) is False

    # 2. Editing a sample_id must fail verification
    AuditEngine.save_json_report(audit, report_file)
    data = json.loads(report_file.read_text(encoding="utf-8"))
    data["sample_records"][0]["sample_id"] = "SAM99"
    report_file.write_text(json.dumps(data), encoding="utf-8")
    assert AuditEngine.verify_report(report_file, audit.reconciled_sha256) is False
