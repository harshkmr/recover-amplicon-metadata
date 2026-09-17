from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Heredoc:
    """Represents a shell heredoc block discovered in %post, %files, or %runscript."""
    delimiter: str
    target_path: Optional[str]
    content: str
    start_line: int
    end_line: int
    is_quoted: bool = False


@dataclass(frozen=True)
class ParsedSection:
    """A section of an Apptainer definition file (e.g. %labels, %post)."""
    name: str
    raw_text: str
    lines: tuple[tuple[int, str], ...] = field(default_factory=tuple)  # (line_no, line_content)


@dataclass(frozen=True)
class ApptainerSpec:
    """Parsed in-memory representation of an Apptainer definition file."""
    source_name: str
    headers: dict[str, str] = field(default_factory=dict)
    sections: dict[str, ParsedSection] = field(default_factory=dict)
    heredocs: tuple[Heredoc, ...] = field(default_factory=tuple)
    raw_content: str = ""

    def get_section_text(self, name: str) -> str:
        sec = self.sections.get(name.lower())
        return sec.raw_text if sec else ""


class ApptainerParser:
    """
    Purely static parser for Apptainer/Singularity definition files.
    Processes the file as plain text without container tool execution.
    """

    SECTION_HEADER_RE = re.compile(r"^%([a-zA-Z0-9_-]+)(?:\s+(.*))?$")

    HEREDOC_START_RE = re.compile(
        r"(?:cat|tee(?:\s+-[a-zA-Z]+)*)\s*(?:>\s*([^\s<]+)|>>\s*([^\s<]+))?\s*<<-?\s*(['\"]?)([A-Za-z0-9_]+)\3(?:\s*(?:>|>>)\s*([^\s\n\r]+))?"
    )

    @classmethod
    def parse_file(cls, path: str | Path) -> ApptainerSpec:
        p = Path(path)
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        return cls.parse_text(content, source_name=str(p))

    @classmethod
    def parse_text(cls, content: str, source_name: str = "<memory>") -> ApptainerSpec:
        headers: dict[str, str] = {}
        sections: dict[str, ParsedSection] = {}

        lines = content.splitlines()
        current_section_name: Optional[str] = None
        current_section_lines: list[tuple[int, str]] = []

        def commit_current_section():
            if current_section_name is not None:
                raw_sec_text = "\n".join(t for _, t in current_section_lines)
                sections[current_section_name] = ParsedSection(
                    name=current_section_name,
                    raw_text=raw_sec_text,
                    lines=tuple(current_section_lines),
                )

        for line_idx, line in enumerate(lines, start=1):
            stripped = line.strip()

            sec_match = cls.SECTION_HEADER_RE.match(stripped)
            if sec_match:
                commit_current_section()
                current_section_name = sec_match.group(1).lower()
                current_section_lines = []
                continue

            if current_section_name is None:
                if stripped.startswith("#") or not stripped:
                    continue
                if ":" in stripped:
                    key, val = stripped.split(":", 1)
                    headers[key.strip()] = val.strip()
                else:
                    logger.debug("Skipping unrecognized header line %d: %s", line_idx, stripped)
            else:
                current_section_lines.append((line_idx, line))

        commit_current_section()

        heredocs = cls._extract_heredocs(lines)

        return ApptainerSpec(
            source_name=source_name,
            headers=headers,
            sections=sections,
            heredocs=tuple(heredocs),
            raw_content=content,
        )

    @classmethod
    def _extract_heredocs(cls, lines: list[str]) -> list[Heredoc]:
        heredocs: list[Heredoc] = []
        i = 0
        n = len(lines)

        while i < n:
            line = lines[i]
            match = cls.HEREDOC_START_RE.search(line)
            if match:
                target1 = match.group(1) or match.group(2)
                quote_char = match.group(3)
                delimiter = match.group(4)
                target2 = match.group(5)
                target = (target2 or target1 or "").strip().strip("'\"") or None
                is_quoted = bool(quote_char)

                start_line = i + 1
                body_lines: list[str] = []
                i += 1
                found_end = False

                while i < n:
                    curr = lines[i]
                    if curr.strip() == delimiter:
                        end_line = i + 1
                        heredocs.append(
                            Heredoc(
                                delimiter=delimiter,
                                target_path=target,
                                content="\n".join(body_lines),
                                start_line=start_line,
                                end_line=end_line,
                                is_quoted=is_quoted,
                            )
                        )
                        found_end = True
                        break
                    else:
                        body_lines.append(curr)
                    i += 1

                if not found_end and body_lines:
                    logger.warning("Unterminated heredoc delimited by %s starting at line %d", delimiter, start_line)
                    heredocs.append(
                        Heredoc(
                            delimiter=delimiter,
                            target_path=target,
                            content="\n".join(body_lines),
                            start_line=start_line,
                            end_line=n,
                            is_quoted=is_quoted,
                        )
                    )
            i += 1

        return heredocs
