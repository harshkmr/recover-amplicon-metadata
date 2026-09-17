from __future__ import annotations

import re
from typing import Optional

from amplicon_recovery.models import (
    ConfidenceLevel,
    ExtractedFastqEvidence,
    ExtractedPrimerScheme,
    ExtractedSample,
    ExtractedToolLabel,
    Platform,
    ReconciliationRecord,
    RunMetadata,
)


class ReconciliationEngine:
    """
    Reconciles disparate forensic evidence (sample sheets, tool labels,
    primer schemes, and FASTQ evidence) into normalized records.
    """

    @classmethod
    def reconcile(
        cls,
        spec_name: str,
        raw_text: str,
        samples: list[ExtractedSample],
        schemes: list[ExtractedPrimerScheme],
        tools: list[ExtractedToolLabel],
        fastq_evidence: list[ExtractedFastqEvidence],
    ) -> tuple[RunMetadata, list[ReconciliationRecord]]:
        # 1. Infer Run ID
        run_id = cls._infer_run_id(spec_name, raw_text, tools)

        # 2. Infer Platform and Instrument
        platform, instrument = cls._infer_platform_and_instrument(raw_text, tools, fastq_evidence)

        # 3. Infer Run Date if present
        run_date = cls._infer_run_date(raw_text, run_id)

        run = RunMetadata(
            run_id=run_id,
            platform=platform,
            instrument=instrument,
            run_date=run_date,
            spec_source_path=spec_name,
        )

        # 4. Resolve default primer scheme string
        primary_scheme = schemes[0].scheme_name + " " + schemes[0].version if schemes else "SARS-CoV-2-Amplicon"

        # 5. Build barcode to FASTQ evidence mapping
        bc_to_r1: dict[str, str] = {}
        bc_to_r2: dict[str, str] = {}
        bc_to_snippets: dict[str, list[str]] = {}

        for fq in fastq_evidence:
            if not fq.barcode:
                continue
            norm_bc = cls._norm_barcode(fq.barcode)
            if fq.read_pair == "R2":
                bc_to_r2[norm_bc] = fq.filename_pattern
            else:
                bc_to_r1[norm_bc] = fq.filename_pattern

            if fq.command_snippet:
                bc_to_snippets.setdefault(norm_bc, []).append(fq.command_snippet)

        # 6. Reconcile Samples
        reconciled: list[ReconciliationRecord] = []
        registered_barcodes: set[str] = set()

        for smp in samples:
            norm_bc = cls._norm_barcode(smp.barcode)
            registered_barcodes.add(norm_bc)

            scheme_name = smp.primer_scheme_hint or primary_scheme
            r1 = bc_to_r1.get(norm_bc)
            r2 = bc_to_r2.get(norm_bc)

            evidence_sources = [f"samplesheet:{smp.source_file}"]
            confidence = ConfidenceLevel.MEDIUM

            if r1 or r2 or norm_bc in bc_to_snippets:
                evidence_sources.append("fastq_evidence")
                confidence = ConfidenceLevel.HIGH

            if smp.primer_scheme_hint:
                evidence_sources.append("explicit_scheme_hint")

            reconciled.append(
                ReconciliationRecord(
                    sample_id=smp.sample_id,
                    sample_name=smp.sample_name,
                    barcode=norm_bc,
                    primer_scheme=scheme_name,
                    fastq_r1=r1,
                    fastq_r2=r2,
                    confidence=confidence,
                    evidence_sources=evidence_sources,
                    notes=f"Recovered from {smp.source_file}",
                )
            )

        # 7. Identify uncataloged barcodes present only in FASTQ/command loops
        for fq in fastq_evidence:
            if not fq.barcode:
                continue
            norm_bc = cls._norm_barcode(fq.barcode)
            if norm_bc not in registered_barcodes:
                registered_barcodes.add(norm_bc)
                reconciled.append(
                    ReconciliationRecord(
                        sample_id=f"RECOVERED_{norm_bc.upper()}",
                        sample_name=f"Sample_{norm_bc}",
                        barcode=norm_bc,
                        primer_scheme=primary_scheme,
                        fastq_r1=bc_to_r1.get(norm_bc),
                        fastq_r2=bc_to_r2.get(norm_bc),
                        confidence=ConfidenceLevel.INFERRED,
                        evidence_sources=["fastq_evidence_only"],
                        notes="Discovered in bash loop/command without sample sheet entry",
                    )
                )

        return run, reconciled

    @classmethod
    def _infer_run_id(cls, spec_name: str, raw_text: str, tools: list[ExtractedToolLabel]) -> str:
        # Check environment variable RUN_ID
        m_env = re.search(r"RUN_ID\s*=\s*([^\s\n\r]+)", raw_text)
        if m_env:
            return m_env.group(1).strip("'\"")

        # Check %labels
        for t in tools:
            if t.key.lower() in ("run_id", "run", "runid"):
                return t.value

        # Check filename pattern
        m_file = re.search(r"(RUN[-_][0-9A-Za-z_-]+)", spec_name)
        if m_file:
            return m_file.group(1)

        # Fallback to sanitized spec name
        base = re.sub(r"\.[^.]+$", "", spec_name.split("/")[-1].split("\\")[-1])
        return f"RUN_{base.upper()}"

    @classmethod
    def _infer_platform_and_instrument(
        cls, raw_text: str, tools: list[ExtractedToolLabel], fastq_evidence: list[ExtractedFastqEvidence]
    ) -> tuple[Platform, Optional[str]]:
        text_lower = raw_text.lower()
        tool_names = {t.tool_name.lower() for t in tools}

        is_illumina = (
            "illumina" in text_lower
            or "bwa" in tool_names
            or "ivar" in tool_names
            or any(fq.read_pair in ("R1", "R2") for fq in fastq_evidence)
        )
        is_nanopore = (
            "nanopore" in text_lower
            or "ont" in text_lower
            or "medaka" in tool_names
            or "artic minion" in text_lower
            or "gridion" in text_lower
            or "promethion" in text_lower
            or "minion" in text_lower
        )

        if is_nanopore and not is_illumina:
            instrument = "MinION/GridION"
            if "gridion" in text_lower:
                instrument = "GridION"
            elif "promethion" in text_lower:
                instrument = "PromethION"
            return Platform.NANOPORE, instrument
        elif is_illumina:
            instrument = "NextSeq/MiSeq"
            if "novaseq" in text_lower:
                instrument = "NovaSeq"
            elif "miseq" in text_lower:
                instrument = "MiSeq"
            return Platform.ILLUMINA, instrument
        return Platform.UNKNOWN, None

    @classmethod
    def _infer_run_date(cls, raw_text: str, run_id: str) -> Optional[str]:
        # Date pattern YYYYMMDD or YYYY-MM-DD
        m_date = re.search(r"\b(202[0-9])[-_]?([01][0-9])[-_]?([0-3][0-9])\b", run_id + " " + raw_text)
        if m_date:
            return f"{m_date.group(1)}-{m_date.group(2)}-{m_date.group(3)}"
        return None

    @staticmethod
    def _norm_barcode(barcode: str) -> str:
        b = barcode.strip().lower()
        # Ensure barcode01 style for single digits
        m = re.match(r"^barcode([0-9])$", b)
        if m:
            return f"barcode0{m.group(1)}"
        m_nb = re.match(r"^nb([0-9])$", b)
        if m_nb:
            return f"nb0{m_nb.group(1)}"
        m_bc = re.match(r"^bc([0-9])$", b)
        if m_bc:
            return f"bc0{m_bc.group(1)}"
        return b
