from amplicon_recovery.models import (
    AuditSummary,
    ConfidenceLevel,
    ExtractedSample,
    Platform,
    ReconciliationRecord,
    RunMetadata,
)


def test_models_instantiation_and_serialization():
    sample = ExtractedSample(
        sample_id="SAM001",
        sample_name="Patient-A",
        barcode="barcode01",
        primer_scheme_hint="ARTIC-v4.1",
        source_file="/data/samples.csv",
    )
    assert sample.sample_id == "SAM001"
    assert sample.barcode == "barcode01"

    rec = ReconciliationRecord(
        sample_id="SAM001",
        sample_name="Patient-A",
        barcode="barcode01",
        primer_scheme="ARTIC v4.1",
        confidence=ConfidenceLevel.HIGH,
        evidence_sources=["samplesheet", "bash_loop"],
    )
    d = rec.to_dict()
    assert d["sample_id"] == "SAM001"
    assert d["confidence"] == "HIGH"
    assert "bash_loop" in d["evidence_sources"]


def test_audit_summary_deterministic_dict():
    audit = AuditSummary(
        source_spec_file="spec.def",
        source_sha256="abc123hash",
        run_id="RUN_01",
        total_samples_recovered=10,
        total_barcodes_assigned=10,
        primer_schemes_detected=["ARTIC v4.1", "ARTIC v3"],
        tools_detected={"Medaka": "1.7.2", "ARTIC": "1.2.1"},
        confidence_breakdown={"HIGH": 8, "MEDIUM": 2},
        reconciled_sha256="def456hash",
        created_at="2026-09-18T00:00:00Z",
    )
    ad = audit.to_dict()
    assert ad["primer_schemes_detected"] == ["ARTIC v3", "ARTIC v4.1"]
    assert list(ad["tools_detected"].keys()) == ["ARTIC", "Medaka"]
