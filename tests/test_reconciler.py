from amplicon_recovery.models import (
    ConfidenceLevel,
    ExtractedFastqEvidence,
    ExtractedPrimerScheme,
    ExtractedSample,
    ExtractedToolLabel,
    Platform,
)
from amplicon_recovery.reconciler import ReconciliationEngine


def test_reconciliation_engine_matching():
    extracted_samples = [
        ExtractedSample(sample_id="S01", sample_name="Sample-1", barcode="barcode01"),
        ExtractedSample(sample_id="S02", sample_name="Sample-2", barcode="barcode02"),
    ]

    schemes = [
        ExtractedPrimerScheme(
            scheme_name="ARTIC",
            version="V4.1",
            bed_reference="nCoV-2019/V4.1/nCoV-2019.primer.bed",
        )
    ]

    tools = [
        ExtractedToolLabel(key="Tool_ARTIC", value="1.2.1", tool_name="ARTIC", version="1.2.1"),
        ExtractedToolLabel(key="Tool_Medaka", value="1.7.2", tool_name="Medaka", version="1.7.2"),
    ]

    fastq_evidence = [
        ExtractedFastqEvidence(
            filename_pattern="/reads/run_barcode01.fastq.gz",
            barcode="barcode01",
            read_pair="SE",
        )
    ]

    run, reconciled_samples = ReconciliationEngine.reconcile(
        spec_name="damaged_run.def",
        raw_text="artic minion /reads/run_barcode01.fastq.gz",
        samples=extracted_samples,
        schemes=schemes,
        tools=tools,
        fastq_evidence=fastq_evidence,
    )

    assert run.platform == Platform.NANOPORE
    assert len(reconciled_samples) == 2

    s1 = next(s for s in reconciled_samples if s.sample_id == "S01")
    assert s1.barcode == "barcode01"
    assert s1.confidence == ConfidenceLevel.HIGH  # Supported by both sample sheet and fastq evidence
    assert s1.fastq_r1 == "/reads/run_barcode01.fastq.gz"

    s2 = next(s for s in reconciled_samples if s.sample_id == "S02")
    assert s2.barcode == "barcode02"
    assert s2.confidence == ConfidenceLevel.MEDIUM  # Found in sample sheet alone
