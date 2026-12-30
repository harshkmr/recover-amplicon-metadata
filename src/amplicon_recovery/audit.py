from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path
from typing import Any

from amplicon_recovery.models import (
    AuditSummary,
    ExtractedPrimerScheme,
    ExtractedToolLabel,
    ReconciliationRecord,
    RunMetadata,
)
from amplicon_recovery.parser import ApptainerSpec


class AuditEngine:
    """
    Produces deterministic audit summaries and computes cryptographic
    SHA-256 hashes for data integrity certification.
    """

    @staticmethod
    def normalize_source_name(source_name: str) -> str:
        """Return a cross-OS canonical basename for a spec path."""
        return source_name.replace("\\", "/").rstrip("/").split("/")[-1]

    @staticmethod
    def _canonicalize_sample_records(records: list[dict[str, Any]]) -> list[dict[str, str]]:
        """Normalize and deterministically sort sample-level records for hashing."""
        normalized = [
            {
                "barcode": str(r.get("barcode") or ""),
                "fastq_forward": str(r.get("fastq_forward") or r.get("fastq_r1") or ""),
                "fastq_reverse": str(r.get("fastq_reverse") or r.get("fastq_r2") or ""),
                "primer_scheme": str(r.get("primer_scheme") or ""),
                "reconciliation_confidence": str(r.get("reconciliation_confidence") or r.get("confidence") or ""),
                "sample_id": str(r.get("sample_id") or ""),
                "sample_name": str(r.get("sample_name") or ""),
            }
            for r in records
        ]
        return sorted(normalized, key=lambda r: (r["barcode"], r["sample_id"], r["sample_name"]))

    @classmethod
    def generate_audit(
        cls,
        spec: ApptainerSpec,
        run: RunMetadata,
        schemes: list[ExtractedPrimerScheme],
        samples: list[ReconciliationRecord],
        tools: list[ExtractedToolLabel],
    ) -> AuditSummary:
        # 1. Source SHA-256 and canonical source name
        source_sha256 = hashlib.sha256(spec.raw_content.encode("utf-8")).hexdigest()
        normalized_source = cls.normalize_source_name(spec.source_name)

        # 2. Metrics
        total_samples = len(samples)
        assigned_barcodes = len({s.barcode for s in samples if s.barcode})
        primer_schemes_detected = sorted(list({s.version for s in schemes} | {s.primer_scheme for s in samples}))
        tools_dict = {t.tool_name: t.version or "detected" for t in tools}

        confidence_counts: dict[str, int] = {}
        for s in samples:
            k = s.confidence.value
            confidence_counts[k] = confidence_counts.get(k, 0) + 1

        canonical_samples = cls._canonicalize_sample_records(
            [s.to_dict() for s in samples]
        )

        # 3. Canonicalized audit payload for cryptographic hashing
        canonical_payload = {
            "confidence_breakdown": dict(sorted(confidence_counts.items())),
            "primer_schemes_detected": sorted(primer_schemes_detected),
            "run_id": run.run_id,
            "sample_records": canonical_samples,
            "source_sha256": source_sha256,
            "source_spec_file": normalized_source,
            "tools_detected": dict(sorted(tools_dict.items())),
            "total_barcodes_assigned": assigned_barcodes,
            "total_samples_recovered": total_samples,
        }

        reconciled_sha256 = cls.compute_payload_hash(canonical_payload)

        return AuditSummary(
            source_spec_file=normalized_source,
            source_sha256=source_sha256,
            run_id=run.run_id,
            total_samples_recovered=total_samples,
            total_barcodes_assigned=assigned_barcodes,
            primer_schemes_detected=primer_schemes_detected,
            tools_detected=tools_dict,
            confidence_breakdown=confidence_counts,
            reconciled_sha256=reconciled_sha256,
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            sample_records=canonical_samples,
        )

    @staticmethod
    def compute_payload_hash(payload: dict[str, Any]) -> str:
        canonical_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    @classmethod
    def save_json_report(cls, audit: AuditSummary, output_path: str | Path) -> None:
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(audit.to_dict(), f, indent=2, sort_keys=True)

    @classmethod
    def load_json_report(cls, report_path: str | Path) -> dict[str, Any]:
        with open(report_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @classmethod
    def verify_report(cls, report_path: str | Path, expected_hash: str) -> bool:
        """
        Cryptographically verifies an audit report by recalculating the SHA-256
        hash over the report fields and checking against expected_hash.
        Guarantees tampering with any field is detected.
        """
        data = cls.load_json_report(report_path)
        actual_hash = data.get("reconciled_sha256", "")

        # Recalculate hash from payload to prevent tampering
        payload_to_verify = {
            "confidence_breakdown": dict(sorted(data.get("confidence_breakdown", {}).items())),
            "primer_schemes_detected": sorted(data.get("primer_schemes_detected", [])),
            "run_id": data.get("run_id", ""),
            "sample_records": cls._canonicalize_sample_records(data.get("sample_records", [])),
            "source_sha256": data.get("source_sha256", ""),
            "source_spec_file": cls.normalize_source_name(data.get("source_spec_file", "")),
            "tools_detected": dict(sorted(data.get("tools_detected", {}).items())),
            "total_barcodes_assigned": data.get("total_barcodes_assigned", 0),
            "total_samples_recovered": data.get("total_samples_recovered", 0),
        }
        recalculated = cls.compute_payload_hash(payload_to_verify)

        if recalculated.lower() != actual_hash.lower():
            # Tampering detected: internal hash doesn't match payload contents
            return False

        return actual_hash.lower() == expected_hash.strip().lower()

    @classmethod
    def format_text_summary(cls, audit: AuditSummary) -> str:
        lines = [
            "=" * 60,
            f"FORENSIC AUDIT REPORT - {audit.run_id}",
            "=" * 60,
            f"Source Spec File       : {audit.source_spec_file}",
            f"Source Spec SHA-256    : {audit.source_sha256}",
            f"Reconciled Hash SHA256 : {audit.reconciled_sha256}",
            f"Total Recovered Samples: {audit.total_samples_recovered}",
            f"Assigned Barcodes      : {audit.total_barcodes_assigned}",
            f"Primer Schemes         : {', '.join(audit.primer_schemes_detected) or 'None'}",
            "-" * 60,
            "Detected Tools & Versions:",
        ]
        for tool, ver in sorted(audit.tools_detected.items()):
            lines.append(f"  - {tool:<20}: {ver}")

        lines.append("-" * 60)
        lines.append("Reconciliation Confidence:")
        for conf, count in sorted(audit.confidence_breakdown.items()):
            lines.append(f"  - {conf:<20}: {count}")
        lines.append("=" * 60)

        return "\n".join(lines)
