# Spec: Recover Amplicon Metadata from Apptainer Specs with SQLite

## Problem Statement

During high-throughput SARS-CoV-2 genomic surveillance, laboratories generated sequencing runs using amplicon protocols (such as ARTIC or Midnight) on platforms like Oxford Nanopore and Illumina. When central Laboratory Information Management Systems (LIMS) or sample tracking databases suffer corruption or data loss, vital run metadata—including sample-to-barcode mappings, primer scheme versions, FASTQ file associations, and bioinformatics pipeline tool versions—becomes unavailable. However, the frozen Apptainer (Singularity) container recipe files (`.def`) used for these runs often preserve critical forensic traces: embedded sample sheets in heredocs, tool labels, primer bed download URLs, and FASTQ processing shell loops. Re-running or building these legacy containers is infeasible, resource-intensive, and security-risky in offline environments. Laboratories require a lightweight, purely static forensic parser and reconciliation tool that extracts these metadata fragments and reconstructs a normalized, queryable SQLite registry with cryptographic audit verification.

## Solution

A standalone Python command-line forensic tool and library that treats Apptainer definition files strictly as static plain-text artifacts (without building or invoking container runtimes). The engine uses lexical section splitting, shell heredoc parsing, and pattern extraction to mine:
1. Embedded sample sheets (CSV/TSV tables)
2. Tool labels and pipeline versions (`%labels`)
3. Primer scheme bed file references and versions (`wget`/`curl` calls, paths)
4. FASTQ read naming conventions and barcode assignments

The tool reconciles overlapping or partial evidence into a normalized relational SQLite database (`runs`, `samples`, `primer_schemes`, `tool_metadata`, `audit_log`) and generates a deterministic SHA-256 audit report for provenance verification.

## User Stories

1. As a bioinformatician, I want to extract sample metadata from an Apptainer `.def` file without building or running a container, so that I can inspect legacy runs safely and quickly on any machine.
2. As a lab manager, I want embedded sample-sheet fragments (CSV/TSV) automatically discovered within `%post` or `%files` heredocs, so that manual data re-entry is avoided.
3. As a quality assurance analyst, I want primer bed references parsed and matched to standard schemes (e.g. ARTIC v3, ARTIC v4, ARTIC v4.1, Midnight), so that variant calling lineages can be interpreted accurately.
4. As a forensic auditor, I want container `%labels` extracted into a structured tool metadata table, so that pipeline tool versions (e.g. pangolin, nextclade, samtools) are historically documented.
5. As a data engineer, I want FASTQ naming conventions and barcode tokens parsed from shell commands, so that missing read files can be linked to recovered sample IDs.
6. As a database administrator, I want recovered entities stored in a normalized SQLite database with foreign keys and indexes, so that I can run standard SQL queries to inspect runs and samples.
7. As a compliance officer, I want a deterministic SHA-256 audit hash generated for every recovery run, so that forensic integrity and reproducibility can be certified.
8. As a bioinformatician, I want confidence levels (`HIGH`, `MEDIUM`, `INFERRED`) assigned to recovered records, so that ambiguous or partial data can be flagged for human review.
9. As a developer, I want a simple CLI tool (`recover`, `inspect`, `verify`), so that metadata recovery can be integrated into automated batch recovery scripts.
10. As a software engineer, I want comprehensive integration tests against offline fixtures, so that regressions in parsing edge cases or scheme formats are caught immediately.

## Implementation Decisions

1. **Static Plain-Text Parser**:
   - The parser splits `.def` files into recognized Apptainer blocks (`%labels`, `%post`, `%environment`, `%files`, `%runscript`, `%help`).
   - Shell heredocs (`cat << 'EOF'`, `cat << EOF > file`) are extracted into memory as virtual files for downstream tabular parsing.
   - Container execution and container building are completely avoided.

2. **Modular Forensic Extractors**:
   - `SampleSheetExtractor`: Identifies CSV/TSV table formats regardless of delimiter (comma, tab, semicolon) and maps heterogeneous headers (`Sample_ID`, `sample_name`, `Barcode`, `NB_index`).
   - `ToolLabelExtractor`: Parses key-value metadata from `%labels` blocks and comments.
   - `PrimerSchemeExtractor`: Detects URLs, repository paths, and filenames referencing primer BED coordinates (e.g., ARTIC v3/v4/v4.1, Midnight).
   - `FastqEvidenceExtractor`: Scans shell commands for loops and wildcards matching forward/reverse reads and barcode tokens.

3. **Normalized SQLite Schema**:
   - `runs`: `run_id`, `platform`, `instrument`, `run_date`, `spec_source_path`, `created_at`
   - `primer_schemes`: `scheme_id`, `scheme_name`, `version`, `bed_reference`, `reference_genome`
   - `samples`: `sample_id`, `run_id`, `sample_name`, `barcode`, `primer_scheme_id`, `fastq_forward`, `fastq_reverse`, `reconciliation_confidence`
   - `tool_metadata`: `id`, `run_id`, `tool_name`, `version`, `label_key`, `label_value`
   - `audit_log`: `log_id`, `run_id`, `source_sha256`, `report_sha256`, `samples_recovered`, `created_at`

4. **Deterministic Audit Generation**:
   - An audit summary payload (JSON) is canonicalized (sorted keys, stable float/string formatting) and hashed via SHA-256.

5. **Pure Python Standard Library**:
   - Built exclusively on Python 3.12+ standard libraries (`sqlite3`, `re`, `csv`, `hashlib`, `json`, `argparse`, `pathlib`, `dataclasses`).
   - Test framework uses `pytest`.

## Testing Decisions

- **Seam**: Highest level CLI / API entrypoint (`recover_metadata(def_path, db_path, report_path)`).
- **Fixtures**: Three representative offline Apptainer definition fixtures:
  1. `artic_nanopore_damaged_run.def`: 24-sample Oxford Nanopore multiplex with ARTIC v4.1, Pangolin/Medaka tool labels, and pass FASTQ patterns.
  2. `illumina_paired_run.def`: Illumina paired-end amplicon run with ARTIC v3 bed files, `_R1`/`_R2` reads, and Nextclade labels.
  3. `corrupted_fragmented_run.def`: Fragmented spec testing tolerance to missing headers, malformed heredocs, and unassigned barcodes.
- Tests will strictly evaluate external observable behavior: database contents, sample counts, barcode assignments, scheme detection, and audit hash stability.

## Out of Scope

- Running, testing, or building Apptainer/Singularity container images.
- Uncompressing or parsing actual multi-gigabyte raw `.fastq.gz` binary files.
- Modifying or fixing the original broken upstream LIMS database.

## Further Notes

- The system operates fully offline without requiring network access to external primer repositories.
