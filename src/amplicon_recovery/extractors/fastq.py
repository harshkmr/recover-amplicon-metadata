from __future__ import annotations

import re
from typing import Optional

from amplicon_recovery.models import ExtractedFastqEvidence
from amplicon_recovery.parser import ApptainerSpec


class FastqEvidenceExtractor:
    """
    Extracts FASTQ filenames, pair orientations (R1/R2), and barcode
    associations from pipeline shell commands and loops.
    """

    FASTQ_FILE_RE = re.compile(
        r"([^\s\"'>]+\.(?:fastq|fq)(?:\.gz)?)",
        re.IGNORECASE,
    )
    BARCODE_TOKEN_RE = re.compile(
        r"(?<![a-zA-Z0-9])((?:barcode|bc|nb)[-_]?[0-9]{1,3})(?![a-zA-Z0-9])",
        re.IGNORECASE,
    )
    PAIR_R1_RE = re.compile(r"[_.-](?:R1|1)(?:[_.-][0-9]+)?\.(?:fastq|fq)(?:\.gz)?", re.IGNORECASE)
    PAIR_R2_RE = re.compile(r"[_.-](?:R2|2)(?:[_.-][0-9]+)?\.(?:fastq|fq)(?:\.gz)?", re.IGNORECASE)

    # Shell loops like: for bc in barcode01 barcode02 ...
    LOOP_BARCODES_RE = re.compile(
        r"for\s+([a-zA-Z0-9_]+)\s+in\s+([^;]+);\s*do",
        re.IGNORECASE,
    )

    @classmethod
    def extract(cls, spec: ApptainerSpec) -> list[ExtractedFastqEvidence]:
        evidence: list[ExtractedFastqEvidence] = []
        seen_patterns: set[str] = set()

        for sec_name in ["post", "runscript", "environment"]:
            text = spec.get_section_text(sec_name)
            if not text:
                continue

            # 1. Match explicit fastq paths in commands
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue

                for fq_match in cls.FASTQ_FILE_RE.finditer(stripped):
                    path = fq_match.group(1)
                    if path in seen_patterns:
                        continue
                    seen_patterns.add(path)

                    barcode = cls._extract_barcode(path)
                    read_pair = cls._detect_read_pair(path)

                    evidence.append(
                        ExtractedFastqEvidence(
                            filename_pattern=path,
                            barcode=barcode,
                            read_pair=read_pair,
                            command_snippet=stripped[:120],
                        )
                    )

            # 2. Match bash loops iterating through barcodes
            for loop_match in cls.LOOP_BARCODES_RE.finditer(text):
                var_name, items_str = loop_match.group(1), loop_match.group(2)
                for item in items_str.split():
                    bc_m = cls.BARCODE_TOKEN_RE.search(item)
                    if bc_m:
                        bc = bc_m.group(1).lower()
                        pattern_name = f"loop_derived_{bc}"
                        if pattern_name not in seen_patterns:
                            seen_patterns.add(pattern_name)
                            evidence.append(
                                ExtractedFastqEvidence(
                                    filename_pattern=f"*_{bc}.fastq.gz",
                                    barcode=bc,
                                    read_pair="SE",
                                    command_snippet=loop_match.group(0)[:120],
                                )
                            )

        return evidence

    @classmethod
    def _extract_barcode(cls, text: str) -> Optional[str]:
        m = cls.BARCODE_TOKEN_RE.search(text)
        return m.group(1).lower() if m else None

    @classmethod
    def _detect_read_pair(cls, filename: str) -> Optional[str]:
        if cls.PAIR_R1_RE.search(filename):
            return "R1"
        if cls.PAIR_R2_RE.search(filename):
            return "R2"
        return None
