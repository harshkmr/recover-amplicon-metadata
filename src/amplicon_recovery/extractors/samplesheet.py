import csv
import io
import logging
import re
from typing import Optional

from amplicon_recovery.models import ExtractedSample
from amplicon_recovery.parser import ApptainerSpec, Heredoc

logger = logging.getLogger(__name__)


class SampleSheetExtractor:
    """
    Forensically detects and extracts tabular sample-sheet fragments embedded
    in Apptainer heredocs or inline echo commands.
    """

    SAMPLE_ID_KEYS = {"sample_id", "sampleid", "id", "sample", "sample_name", "samplename"}
    SAMPLE_NAME_KEYS = {"sample_name", "samplename", "name", "patient_id", "patient", "sample"}
    BARCODE_KEYS = {"barcode", "barcode_id", "index_barcode", "nb_index", "barcode_number", "index", "bc"}
    SCHEME_KEYS = {"primer_scheme", "scheme", "primers", "panel", "amplicon_scheme"}

    @classmethod
    def extract(cls, spec: ApptainerSpec) -> list[ExtractedSample]:
        samples: list[ExtractedSample] = []
        seen_keys: set[tuple[str, str]] = set()

        # 1. Search in discovered heredocs
        for hd in spec.heredocs:
            extracted = cls._parse_table_text(hd.content, source_desc=hd.target_path or f"heredoc:L{hd.start_line}")
            for s in extracted:
                key = (s.sample_id, s.barcode)
                if key not in seen_keys:
                    seen_keys.add(key)
                    samples.append(s)

        # 2. If no heredoc yielded samples, search for multi-line echo patterns or inline blocks
        if not samples:
            for sec_name in ["post", "files", "setup", "runscript"]:
                text = spec.get_section_text(sec_name)
                if not text:
                    continue
                extracted = cls._parse_table_text(text, source_desc=f"%{sec_name}_inline")
                for s in extracted:
                    key = (s.sample_id, s.barcode)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        samples.append(s)

        return samples

    @classmethod
    def _parse_table_text(cls, text: str, source_desc: str) -> list[ExtractedSample]:
        results: list[ExtractedSample] = []
        lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]

        if len(lines) < 2:
            return results

        # Try to find header line matching sample and barcode keywords
        header_idx = -1
        delimiter = None

        for idx, line in enumerate(lines[:15]):  # Search within initial lines
            delim = cls._detect_delimiter(line)
            if not delim:
                continue
            cols = [c.strip().lower().replace(" ", "_").replace("-", "_") for c in line.split(delim)]
            has_sample = any(c in cls.SAMPLE_ID_KEYS or "sample" in c for c in cols)
            has_barcode = any(c in cls.BARCODE_KEYS or "barcode" in c or "index" in c for c in cols)

            if has_sample and has_barcode:
                header_idx = idx
                delimiter = delim
                break

        if header_idx == -1 or delimiter is None:
            return results

        # Process tabular lines starting from header
        table_stream = io.StringIO("\n".join(lines[header_idx:]))
        reader = csv.DictReader(table_stream, delimiter=delimiter)

        if not reader.fieldnames:
            return results

        # Map fieldnames to canonical keys
        field_map = cls._map_fieldnames(reader.fieldnames)

        for row in reader:
            # Skip lines that don't look like data (e.g. bash commands interspersed)
            sample_id = None
            sample_name = None
            barcode = None
            scheme_hint = None
            extras: dict[str, str] = {}

            for original_col, val in row.items():
                if not original_col or val is None:
                    continue
                clean_val = val.strip()
                col_type = field_map.get(original_col)

                if col_type == "sample_id":
                    sample_id = clean_val
                elif col_type == "sample_name":
                    sample_name = clean_val
                elif col_type == "barcode":
                    barcode = clean_val
                elif col_type == "primer_scheme":
                    scheme_hint = clean_val
                else:
                    extras[original_col.strip()] = clean_val

            if not sample_id and sample_name:
                sample_id = sample_name
            if not sample_name and sample_id:
                sample_name = sample_id

            if sample_id and barcode:
                norm_barcode = cls._normalize_barcode(barcode)
                results.append(
                    ExtractedSample(
                        sample_id=sample_id,
                        sample_name=sample_name or sample_id,
                        barcode=norm_barcode,
                        primer_scheme_hint=scheme_hint,
                        source_file=source_desc,
                        extra_fields=extras,
                    )
                )
            else:
                logger.debug("Skipping non-sample row in %s: sample_id=%s, barcode=%s", source_desc, sample_id, barcode)

        return results

    @classmethod
    def _detect_delimiter(cls, line: str) -> Optional[str]:
        if "\t" in line:
            return "\t"
        if "," in line:
            return ","
        if ";" in line:
            return ";"
        return None

    @classmethod
    def _map_fieldnames(cls, fieldnames: list[str]) -> dict[str, str]:
        mapping = {}
        has_sample_id = False

        # First pass: check for explicit sample_id
        for col in fieldnames:
            c = col.strip().lower().replace(" ", "_").replace("-", "_")
            if c in ("sample_id", "sampleid", "id"):
                has_sample_id = True
                break

        for col in fieldnames:
            c = col.strip().lower().replace(" ", "_").replace("-", "_")
            if c in cls.BARCODE_KEYS or "barcode" in c or ("index" in c and "sample" not in c):
                mapping[col] = "barcode"
            elif c in ("sample_id", "sampleid", "id"):
                mapping[col] = "sample_id"
            elif c in ("sample_name", "samplename", "name", "patient_id", "patient"):
                mapping[col] = "sample_name"
            elif c == "sample":
                if has_sample_id:
                    mapping[col] = "sample_name"
                else:
                    mapping[col] = "sample_id"
                    has_sample_id = True
            elif c in cls.SCHEME_KEYS:
                mapping[col] = "primer_scheme"
            else:
                mapping[col] = "extra"
        return mapping

    @staticmethod
    def _normalize_barcode(barcode: str) -> str:
        b = barcode.strip()
        # If barcode is just a number like '1' -> 'barcode01'
        if re.match(r"^\d+$", b):
            return f"barcode{int(b):02d}"
        return b
