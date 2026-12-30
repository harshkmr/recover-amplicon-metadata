from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ConfidenceLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFERRED = "INFERRED"


class Platform(str, Enum):
    ILLUMINA = "ILLUMINA"
    NANOPORE = "NANOPORE"
    UNKNOWN = "UNKNOWN"


class ReadPair(str, Enum):
    R1 = "R1"
    R2 = "R2"
    SE = "SE"


@dataclass(frozen=True)
class ExtractedSample:
    """Sample data recovered from embedded sheets or configs."""
    sample_id: str
    sample_name: str
    barcode: str
    primer_scheme_hint: Optional[str] = None
    source_file: str = ""
    extra_fields: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractedToolLabel:
    """Tool metadata and pipeline versions recovered from labels."""
    key: str
    value: str
    tool_name: str
    version: Optional[str] = None
    section: str = "labels"


@dataclass(frozen=True)
class ExtractedPrimerScheme:
    """Primer scheme references, BED files, and versions."""
    scheme_name: str
    version: str
    bed_reference: str
    reference_genome: str = "MN908947.3"
    detection_source: str = ""


@dataclass(frozen=True)
class ExtractedFastqEvidence:
    """FASTQ read paths and barcode associations found in commands."""
    filename_pattern: str
    barcode: Optional[str] = None
    read_pair: Optional[str] = None  # "R1", "R2", or "SE"
    sample_hint: Optional[str] = None
    command_snippet: str = ""


@dataclass(frozen=True)
class ReconciliationRecord:
    """Normalized, reconciled sample record with provenance."""
    sample_id: str
    sample_name: str
    barcode: str
    primer_scheme: str
    fastq_forward: Optional[str] = None
    fastq_reverse: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    evidence_sources: tuple[str, ...] = field(default_factory=tuple)
    notes: str = ""

    def __init__(
        self,
        sample_id: str,
        sample_name: str,
        barcode: str,
        primer_scheme: str,
        fastq_forward: Optional[str] = None,
        fastq_reverse: Optional[str] = None,
        fastq_r1: Optional[str] = None,
        fastq_r2: Optional[str] = None,
        confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM,
        reconciliation_confidence: Optional[str] = None,
        evidence_sources: Any = (),
        notes: str = "",
    ):
        object.__setattr__(self, "sample_id", sample_id)
        object.__setattr__(self, "sample_name", sample_name)
        object.__setattr__(self, "barcode", barcode)
        object.__setattr__(self, "primer_scheme", primer_scheme)
        object.__setattr__(self, "fastq_forward", fastq_forward or fastq_r1)
        object.__setattr__(self, "fastq_reverse", fastq_reverse or fastq_r2)

        conf = confidence
        if reconciliation_confidence is not None:
            conf = ConfidenceLevel(reconciliation_confidence)
        object.__setattr__(self, "confidence", conf)

        if isinstance(evidence_sources, (list, set)):
            object.__setattr__(self, "evidence_sources", tuple(evidence_sources))
        elif isinstance(evidence_sources, tuple):
            object.__setattr__(self, "evidence_sources", evidence_sources)
        else:
            object.__setattr__(self, "evidence_sources", ())

        object.__setattr__(self, "notes", notes)

    @property
    def fastq_r1(self) -> Optional[str]:
        return self.fastq_forward

    @property
    def fastq_r2(self) -> Optional[str]:
        return self.fastq_reverse

    @property
    def reconciliation_confidence(self) -> str:
        return self.confidence.value

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "sample_name": self.sample_name,
            "barcode": self.barcode,
            "primer_scheme": self.primer_scheme,
            "fastq_forward": self.fastq_forward,
            "fastq_reverse": self.fastq_reverse,
            "fastq_r1": self.fastq_forward,
            "fastq_r2": self.fastq_reverse,
            "confidence": self.confidence.value,
            "reconciliation_confidence": self.confidence.value,
            "evidence_sources": list(self.evidence_sources),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class RunMetadata:
    """Sequencing run and container provenance."""
    run_id: str
    platform: Platform = Platform.UNKNOWN
    instrument: Optional[str] = None
    run_date: Optional[str] = None
    spec_source_path: str = ""


@dataclass(frozen=True)
class AuditSummary:
    """Audit payload containing recovery metrics and cryptographic verification."""
    source_spec_file: str
    source_sha256: str
    run_id: str
    total_samples_recovered: int
    total_barcodes_assigned: int
    primer_schemes_detected: list[str]
    tools_detected: dict[str, str]
    confidence_breakdown: dict[str, int]
    reconciled_sha256: str
    created_at: str
    sample_records: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_spec_file": self.source_spec_file,
            "source_sha256": self.source_sha256,
            "run_id": self.run_id,
            "total_samples_recovered": self.total_samples_recovered,
            "total_barcodes_assigned": self.total_barcodes_assigned,
            "primer_schemes_detected": sorted(self.primer_schemes_detected),
            "tools_detected": dict(sorted(self.tools_detected.items())),
            "confidence_breakdown": dict(sorted(self.confidence_breakdown.items())),
            "sample_records": self.sample_records,
            "reconciled_sha256": self.reconciled_sha256,
            "created_at": self.created_at,
        }
