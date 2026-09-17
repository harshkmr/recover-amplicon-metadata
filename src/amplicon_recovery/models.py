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


@dataclass
class ReconciliationRecord:
    """Normalized, reconciled sample record with provenance."""
    sample_id: str
    sample_name: str
    barcode: str
    primer_scheme: str
    fastq_r1: Optional[str] = None
    fastq_r2: Optional[str] = None
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    evidence_sources: list[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "sample_name": self.sample_name,
            "barcode": self.barcode,
            "primer_scheme": self.primer_scheme,
            "fastq_r1": self.fastq_r1,
            "fastq_r2": self.fastq_r2,
            "confidence": self.confidence.value,
            "evidence_sources": self.evidence_sources,
            "notes": self.notes,
        }


@dataclass
class RunMetadata:
    """Sequencing run and container provenance."""
    run_id: str
    platform: Platform = Platform.UNKNOWN
    instrument: Optional[str] = None
    run_date: Optional[str] = None
    spec_source_path: str = ""


@dataclass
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
            "reconciled_sha256": self.reconciled_sha256,
            "created_at": self.created_at,
        }
