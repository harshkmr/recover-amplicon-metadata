from amplicon_recovery.database import AmpliconDatabase
from amplicon_recovery.models import (
    ConfidenceLevel,
    ExtractedPrimerScheme,
    ExtractedToolLabel,
    Platform,
    ReconciliationRecord,
    RunMetadata,
)


def test_database_creation_and_insertion(tmp_path):
    db_file = tmp_path / "test_amplicon.db"
    db = AmpliconDatabase(db_file)
    db.init_schema()

    run = RunMetadata(
        run_id="RUN_TEST_001",
        platform=Platform.NANOPORE,
        instrument="GridION",
        run_date="2023-09-01",
        spec_source_path="/opt/specs/run.def",
    )

    schemes = [
        ExtractedPrimerScheme(
            scheme_name="ARTIC",
            version="V4.1",
            bed_reference="nCoV-2019.primer.bed",
        )
    ]

    samples = [
        ReconciliationRecord(
            sample_id="SAM_001",
            sample_name="Patient-1",
            barcode="barcode01",
            primer_scheme="ARTIC-V4.1",
            fastq_r1="/data/SAM_001_barcode01.fastq.gz",
            confidence=ConfidenceLevel.HIGH,
            evidence_sources=["samplesheet", "fastq_loop"],
        ),
        ReconciliationRecord(
            sample_id="SAM_002",
            sample_name="Patient-2",
            barcode="barcode02",
            primer_scheme="ARTIC-V4.1",
            fastq_r1="/data/SAM_002_barcode02.fastq.gz",
            confidence=ConfidenceLevel.MEDIUM,
            evidence_sources=["samplesheet"],
        ),
    ]

    tools = [
        ExtractedToolLabel(
            key="Tool_Pangolin",
            value="4.3.1",
            tool_name="Pangolin",
            version="4.3.1",
            section="labels",
        )
    ]

    db.save_run_data(
        run=run,
        schemes=schemes,
        samples=samples,
        tools=tools,
        source_sha256="fake_sha256",
        report_sha256="fake_report_sha256",
    )

    # Verification
    retrieved_run = db.get_run("RUN_TEST_001")
    assert retrieved_run is not None
    assert retrieved_run["platform"] == "NANOPORE"
    assert retrieved_run["instrument"] == "GridION"

    retrieved_samples = db.get_samples("RUN_TEST_001")
    assert len(retrieved_samples) == 2
    assert retrieved_samples[0]["sample_id"] == "SAM_001"
    assert retrieved_samples[0]["barcode"] == "barcode01"
    assert retrieved_samples[0]["confidence"] == "HIGH"

    retrieved_tools = db.get_tools("RUN_TEST_001")
    assert len(retrieved_tools) == 1
    assert retrieved_tools[0]["tool_name"] == "Pangolin"
    assert retrieved_tools[0]["version"] == "4.3.1"

    stats = db.get_summary_stats()
    assert stats["total_runs"] == 1
    assert stats["total_samples"] == 2


def test_rerun_is_idempotent_and_preserves_audit_log(tmp_path):
    db_file = tmp_path / "idempotent.db"
    db = AmpliconDatabase(db_file)
    db.init_schema()

    run = RunMetadata(
        run_id="RUN_IDEMP_01",
        platform=Platform.NANOPORE,
        instrument="GridION",
        run_date="2023-09-01",
        spec_source_path="run.def",
    )
    schemes = [
        ExtractedPrimerScheme(
            scheme_name="ARTIC",
            version="V4.1",
            bed_reference="nCoV-2019.primer.bed",
        )
    ]
    samples = [
        ReconciliationRecord(
            sample_id="SAM_001",
            sample_name="Patient-1",
            barcode="barcode01",
            primer_scheme="ARTIC V4.1",
            confidence=ConfidenceLevel.HIGH,
        )
    ]
    tools = [
        ExtractedToolLabel(
            key="Tool_Pangolin",
            value="4.3.1",
            tool_name="Pangolin",
            version="4.3.1",
            section="labels",
        )
    ]

    db.save_run_data(run, schemes, samples, tools, "src_hash_1", "rep_hash_1")
    db.save_run_data(run, schemes, samples, tools, "src_hash_1", "rep_hash_2")

    assert len(db.get_schemes("RUN_IDEMP_01")) == 1
    assert len(db.get_tools("RUN_IDEMP_01")) == 1
    assert len(db.get_samples("RUN_IDEMP_01")) == 1

    audit_entries = db.get_audit_log("RUN_IDEMP_01")
    assert len(audit_entries) == 2
    assert [e["report_sha256"] for e in audit_entries] == ["rep_hash_1", "rep_hash_2"]

    # Ensure DB file handle is cleanly closed and deletable on Windows
    db_file.unlink()
    assert not db_file.exists()
