from __future__ import annotations

import re
from typing import Optional

from amplicon_recovery.models import ExtractedToolLabel
from amplicon_recovery.parser import ApptainerSpec


class ToolLabelExtractor:
    """
    Extracts bioinformatics tool versions, pipeline names, and software metadata
    from %labels and metadata directives.
    """

    KNOWN_TOOLS = [
        "artic", "medaka", "pangolin", "nextclade", "clair3", "ivar",
        "samtools", "bwa", "minimap2", "snakemake", "nextflow", "guppy",
        "dorado", "bcftools", "bedtools", "nanopolish"
    ]

    LABEL_LINE_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)(?:[:=\s]+)(.+)$")

    @classmethod
    def extract(cls, spec: ApptainerSpec) -> list[ExtractedToolLabel]:
        labels: list[ExtractedToolLabel] = []
        seen_keys: set[str] = set()

        labels_sec = spec.sections.get("labels")
        if labels_sec:
            for _, line in labels_sec.lines:
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue

                m = cls.LABEL_LINE_RE.match(stripped)
                if not m:
                    continue

                key, value = m.group(1).strip(), m.group(2).strip()
                if key.lower() in seen_keys:
                    continue
                seen_keys.add(key.lower())

                tool_name, version = cls._resolve_tool_and_version(key, value)
                labels.append(
                    ExtractedToolLabel(
                        key=key,
                        value=value,
                        tool_name=tool_name,
                        version=version,
                        section="labels",
                    )
                )

        # Also scan %post or %environment for tool versions if not in %labels
        for sec_name in ["environment", "post"]:
            text = spec.get_section_text(sec_name)
            for tool in cls.KNOWN_TOOLS:
                if tool not in [l.tool_name.lower() for l in labels]:
                    # Search for tool version patterns like TOOL_VERSION=1.2.3 or tool==1.2.3 or tool/1.2.3
                    pattern = rf"(?:{tool}[_-]version|{tool})[=: ]+([vV]?[0-9]+\.[0-9]+(?:\.[0-9]+)?)"
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        ver = match.group(1).lstrip("vV")
                        labels.append(
                            ExtractedToolLabel(
                                key=f"{tool.upper()}_VERSION",
                                value=ver,
                                tool_name=tool.capitalize(),
                                version=ver,
                                section=sec_name,
                            )
                        )

        return labels

    @classmethod
    def _resolve_tool_and_version(cls, key: str, value: str) -> tuple[str, Optional[str]]:
        clean_key = key.lower().replace("tool_", "").replace("_version", "").replace("-version", "")
        
        # Check if key matches known tool
        for kt in cls.KNOWN_TOOLS:
            if kt in clean_key:
                # Value might be version string like '1.2.1' or 'v1.2.1'
                ver_match = re.search(r"([0-9]+\.[0-9]+(?:\.[0-9a-zA-Z._-]+)?)", value)
                version = ver_match.group(1) if ver_match else value
                return kt.capitalize(), version

        # General label (e.g. Author, Pipeline)
        ver_match = re.search(r"([0-9]+\.[0-9]+(?:\.[0-9a-zA-Z._-]+)?)", value)
        version = ver_match.group(1) if ver_match else None
        return key, version
