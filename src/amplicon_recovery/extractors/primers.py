from __future__ import annotations

import re
from typing import Optional

from amplicon_recovery.models import ExtractedPrimerScheme
from amplicon_recovery.parser import ApptainerSpec


class PrimerSchemeExtractor:
    """
    Identifies primer scheme references, download commands (wget/curl),
    BED files, and scheme versions in Apptainer definitions.
    """

    # Matches ARTIC and Midnight scheme references
    ARTIC_VERSION_RE = re.compile(
        r"(?:ARTIC|nCoV-2019|ncov)[/_ -]+(?!2019(?:\b|[/_ .-]))(v?[0-9]+(?:\.[0-9]+)*)",
        re.IGNORECASE,
    )
    MIDNIGHT_RE = re.compile(
        r"(?:Midnight(?:-1200)?)[/_ -]*(v?[0-9]+(?:\.[0-9]+)*)?",
        re.IGNORECASE,
    )
    # Explicit wget/curl invocation matching
    DOWNLOAD_CMD_RE = re.compile(
        r"(?:wget|curl)\s+[^\n\r]*(?:-O|-o|--output)\s+([^\s\n\r]+)\s+([^\s\n\r]+)",
        re.IGNORECASE,
    )
    BED_URL_RE = re.compile(
        r"(https?://[^\s\"']+(?:primer\.bed|\.bed)[^\s\"']*)",
        re.IGNORECASE,
    )
    BED_PATH_RE = re.compile(
        r"(/[^\s\"']+(?:primer\.bed|\.bed))",
        re.IGNORECASE,
    )

    @classmethod
    def extract(cls, spec: ApptainerSpec) -> list[ExtractedPrimerScheme]:
        schemes: list[ExtractedPrimerScheme] = []
        seen: set[str] = set()

        all_text = spec.raw_content

        # 1. Look for explicit wget/curl download commands
        for cmd_match in cls.DOWNLOAD_CMD_RE.finditer(all_text):
            target_path, src_url = cmd_match.group(1), cmd_match.group(2)
            for item in (src_url, target_path):
                scheme = cls._build_scheme_from_text(item, detection_source="download_cmd")
                if scheme and scheme.version not in seen:
                    seen.add(scheme.version)
                    schemes.append(scheme)

        # 2. Look for explicit BED URLs or paths
        for url_match in cls.BED_URL_RE.finditer(all_text):
            url = url_match.group(1)
            scheme = cls._build_scheme_from_text(url, detection_source="url")
            if scheme and scheme.version not in seen:
                seen.add(scheme.version)
                schemes.append(scheme)

        for path_match in cls.BED_PATH_RE.finditer(all_text):
            path = path_match.group(1)
            # Ignore apt or standard system paths
            if "/opt/" in path or "/data/" in path or "/schemes/" in path or "primer" in path.lower():
                scheme = cls._build_scheme_from_text(path, detection_source="path")
                if scheme and scheme.version not in seen:
                    seen.add(scheme.version)
                    schemes.append(scheme)

        # 2. Look for environment variables like PRIMER_SCHEME=ARTIC/V4.1
        env_match = re.search(r"PRIMER_SCHEME\s*=\s*([^\s\n\r]+)", all_text)
        if env_match:
            env_val = env_match.group(1).strip("'\"")
            scheme = cls._build_scheme_from_text(env_val, detection_source="environment")
            if scheme and scheme.version not in seen:
                seen.add(scheme.version)
                schemes.append(scheme)

        # 3. Look for mentions in %post commands (e.g. artic minion ... nCoV-2019/V4.1)
        post_text = spec.get_section_text("post")
        for match in cls.ARTIC_VERSION_RE.finditer(post_text):
            ver_raw = match.group(1)
            ver = f"V{ver_raw.lstrip('vV')}"
            if ver not in seen:
                seen.add(ver)
                schemes.append(
                    ExtractedPrimerScheme(
                        scheme_name="ARTIC",
                        version=ver,
                        bed_reference=f"nCoV-2019/{ver}/nCoV-2019.primer.bed",
                        reference_genome="MN908947.3",
                        detection_source="post_command",
                    )
                )

        return schemes

    @classmethod
    def _build_scheme_from_text(cls, text: str, detection_source: str) -> Optional[ExtractedPrimerScheme]:
        # Check Midnight
        m_mid = cls.MIDNIGHT_RE.search(text)
        if m_mid:
            ver = m_mid.group(1) or "1200"
            return ExtractedPrimerScheme(
                scheme_name="Midnight",
                version=f"Midnight-{ver.lstrip('vV')}",
                bed_reference=text,
                reference_genome="MN908947.3",
                detection_source=detection_source,
            )

        # Check ARTIC
        m_artic = cls.ARTIC_VERSION_RE.search(text)
        if m_artic:
            ver_num = m_artic.group(1).lstrip("vV")
            return ExtractedPrimerScheme(
                scheme_name="ARTIC",
                version=f"V{ver_num}",
                bed_reference=text,
                reference_genome="MN908947.3",
                detection_source=detection_source,
            )

        if "primer.bed" in text.lower() or "nCoV-2019" in text:
            return ExtractedPrimerScheme(
                scheme_name="SARS-CoV-2-Amplicon",
                version="Unknown",
                bed_reference=text,
                reference_genome="MN908947.3",
                detection_source=detection_source,
            )

        return None
