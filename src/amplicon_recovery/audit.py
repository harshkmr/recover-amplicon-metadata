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

    @classmethod
    def generate_audit(
        cls,
        spec: ApptainerSpec,
        run: RunMetadata,
        schemes: list[ExtractedPrimerScheme],
        samples: list[ReconciliationRecord],
        tools: list[ExtractedToolLabel],
    ) -> AuditSummary:
        # 1. Source SHA-256
        source_sha256 = hashlib.sha256(spec.raw_content.encode("utf-8")).hexdigest()

        # 2. Metrics
        total_samples = len(samples)
        assigned_barcodes = len({s.barcode for s in samples if s.barcode})
        primer_schemes_detected = sorted(list({s.version for s in schemes} | {s.primer_scheme for s in samples}))

        tools_dict = {t.tool_name: t.version or "detected" for t in tools}

        confidence_counts: dict[str, int] = {}
        for s in samples:
            k = s.confidence.value
            confidence_counts[k] = confidence_counts.get(k, 0) + 1

        # 3. Canonicalized payload for deterministic hashing
        canonical_samples = sorted(
            [
                {
                    "sample_id": s.sample_id,
                    "sample_name": s.sample_name,
                    "barcode": s.barcode,
                    "primer_scheme": s.primer_scheme,
                    "fastq_r1": s.fastq_r1 or "",
                    "fastq_r2": s.fastq_r2 or "",
                    "confidence": s.confidence.value,
                }
                for s in samples
            ],
            key=lambda x: (x["barcode"], x["sample_id"]),
        )

        canonical_payload = {
            "run_id": run.run_id,
            "platform": run.platform.value,
            "source_sha256": source_sha256,
            "samples": canonical_samples,
            "schemes": sorted([{"name": sc.scheme_name, "version": sc.version} for sc in schemes], key=lambda x: (x["name"], x["version"])),
            "tools": dict(sorted(tools_dict.items())),
        }

        canonical_bytes = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        reconciled_sha256 = hashlib.sha256(canonical_bytes).hexdigest()

        return AuditSummary(
            source_spec_file=spec.source_name,
            source_sha256=source_sha256,
            run_id=run.run_id,
            total_samples_recovered=total_samples,
            total_barcodes_assigned=assigned_barcodes,
            primer_schemes_detected=primer_schemes_detected,
            tools_detected=tools_dict,
            confidence_breakdown=confidence_counts,
            reconciled_sha256=reconciled_sha256,
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )

    @classmethod
    def save_json_report(cls, audit: AuditSummary, output_path: str | Path) -> None:
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(audit.to_dict(), f, indent=2)

    @classmethod
    def load_json_report(cls, report_path: str | Path) -> dict[str, Any]:
        with open(report_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @classmethod
    def verify_report(cls, report_path: str | Path, expected_hash: str) -> bool:
        data = cls.load_json_report(report_path)
        actual = data.get("reconciled_sha256", "")
        return actual.lower() == expected_hash.strip().lower()

    @classmethod
    def format_text_summary(cls, audit: AuditSummary) -> str:
        lines = [
            "=" * 60,
            f"FORENSIC AUDIT REPORT — {audit.run_id}",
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
            lines.append(f"  • {tool:<20}: {ver}")

        lines.append("-" * 60)
        lines.append("Reconciliation Confidence:")
        for conf, count in sorted(audit.confidence_breakdown.items()):
            lines.append(f"  • {conf:<20}: {count}")
        lines.append("=" * 60)

        return "\n".join(lines)
