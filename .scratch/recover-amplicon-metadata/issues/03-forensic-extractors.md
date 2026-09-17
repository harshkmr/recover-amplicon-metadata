# 03 — Forensic Extractors for Sample Sheets, Tools, Primers, and FASTQ Evidence

**What to build:** Forensic extractor modules that parse Apptainer sections and heredocs:
1. `SampleSheetExtractor`: Delimiter-agnostic CSV/TSV parser mapping diverse header schemes (`sample_id`, `barcode`, `NB_index`, `sample_name`).
2. `ToolLabelExtractor`: Key-value extractor for `%labels` and metadata directives (e.g. `artic`, `pangolin`, `nextclade`, `medaka`).
3. `PrimerSchemeExtractor`: Detects primer bed download URLs (`github.com/artic-network/primer-schemes`), directory paths, and versions (`ARTIC v3`, `ARTIC v4`, `ARTIC v4.1`, `Midnight-1200`).
4. `FastqEvidenceExtractor`: Scans shell commands and loops for FASTQ naming conventions (`_R1`/`_R2`, `barcode\d+`).

**Blocked by:** 02 — Apptainer Definition Static Lexer and Heredoc Extractor

**Status:** ready-for-agent

- [ ] Delimiter-agnostic tabular extraction from heredoc contents.
- [ ] Label extractor parses tool and version metadata.
- [ ] Primer scheme identification correctly identifies ARTIC and Midnight versions.
- [ ] FASTQ naming pattern extractor extracts read pairs and barcode references.
