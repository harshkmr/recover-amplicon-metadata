# Recover Amplicon Metadata from Apptainer Specs with SQLite

[![Tests](https://img.shields.io/badge/tests-17%20passed-brightgreen.svg)](#running-tests)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Forensic recovery of missing SARS-CoV-2 amplicon run metadata from damaged laboratory registries by parsing Apptainer (Singularity) definition files (`.def`) strictly as plain-text artifacts. Reconciles recovered sample sheets, tool labels, primer bed references, and FASTQ naming evidence into a normalized SQLite database with deterministic cryptographic audit hashes.

---

## Architecture Overview

```
 Apptainer .def Spec (Plain Text Artifact)
                    │
                    ▼
   1. Static Lexer & Heredoc Extractor
   (Splits %labels, %environment, %post, and shell heredocs)
                    │
                    ▼
   2. Modular Forensic Extractors
   ├── SampleSheetExtractor (CSV/TSV tables embedded in heredocs)
   ├── ToolLabelExtractor   (%labels & comments: ARTIC, Medaka, Pangolin, etc.)
   ├── PrimerSchemeExtractor(Download URLs & paths: ARTIC v3/v4/v4.1, Midnight)
   └── FastqEvidenceExtractor(Read naming patterns, barcode loops, _R1/_R2)
                    │
                    ▼
   3. Reconciliation Engine
   (Cross-references evidence, pairs reads, computes confidence)
                    │
                    ▼
   4. Normalized SQLite Database (ACID, Foreign Keys, Indexes)
   ├── runs
   ├── primer_schemes
   ├── samples
   ├── tool_metadata
   └── audit_log
                    │
                    ▼
   5. Cryptographic Audit Engine
   (Deterministic canonical payload & SHA-256 tamper-proof verification)
```

---

## Key Features

- **Strictly Static Text Parsing**: Never builds, runs, or executes container engines or virtual machines. 100% safe for offline forensic analysis environments.
- **Forensic Evidence Mining**:
  - **Sample-Sheet Fragments**: Discovers CSV/TSV table manifests in shell heredocs (`cat << 'EOF' > ...`) and inline commands.
  - **Tool & Pipeline Labels**: Parses container `%labels` and metadata directives (e.g. ARTIC, Medaka, Pangolin, Nextclade, BWA, iVar).
  - **Primer Scheme Identification**: Normalizes ARTIC (v3, v4, v4.1, v5) and Midnight schemes from BED URLs and paths.
  - **FASTQ Association**: Links forward/reverse reads (`_R1`/`_R2`) and barcode tokens (`barcode01`-`barcode96`, `NB01`-`NB24`) from processing commands.
- **Normalized SQLite Database**: Enforces relational schema with foreign keys and indexes: `runs`, `primer_schemes`, `samples`, `tool_metadata`, and `audit_log`.
- **Reproducible Audit Hashes**: Generates deterministic SHA-256 integrity checksums with cryptographic payload recalculation for tamper detection.
- **Zero External Runtime Dependencies**: Built entirely on Python 3.12+ standard library (`sqlite3`, `re`, `csv`, `hashlib`, `json`, `dataclasses`, `pathlib`).

---

## Quick Start

### Installation

Clone the repository:
```powershell
git clone https://github.com/harshkmr/recover-amplicon-metadata.git
cd recover-amplicon-metadata
```

*(Optional)* Install in editable mode:
```powershell
pip install -e .
```

---

## Usage & CLI Commands

You can run commands directly using the zero-config entrypoint [`amplicon_recover.py`](file:///c:/sars-cov2-py/amplicon_recover.py):

### 1. Recover Metadata into SQLite & Generate Audit Report
```powershell
python amplicon_recover.py recover `
    --def tests/fixtures/artic_nanopore_damaged_run.def `
    --db recovered_amplicon.db `
    --report audit_report.json
```

Output:
```text
============================================================
FORENSIC AUDIT REPORT - NANO_COV2_20230815_RUN01
============================================================
Source Spec File       : tests\fixtures\artic_nanopore_damaged_run.def
Source Spec SHA-256    : 70898ab9a40bd89e7841035176ea1c67563afa1784d94166b62f74e1c561ab89
Reconciled Hash SHA256 : f5e6dec7de445e8e9e759607a601f63a7cdc9f7497144d14f743aa93444c6b76
Total Recovered Samples: 24
Assigned Barcodes      : 24
Primer Schemes         : ARTIC-V4.1, V2019, V4.1
------------------------------------------------------------
Detected Tools & Versions:
  - ARTIC               : 1.2.3
  - Instrument          : detected
  - Maintainer          : detected
  - Medaka              : 1.8.0
  - Nextclade           : 2.14.1
  - Pangolin            : 4.3.1
  - Pipeline            : detected
  - Pipeline_Version    : 3.2.0
  - Platform            : detected
------------------------------------------------------------
Reconciliation Confidence:
  - HIGH                : 24
============================================================

[OK] Metadata successfully reconciled into SQLite: recovered_amplicon.db
[OK] Audit report written to: audit_report.json
```

### 2. Inspect the Recovered SQLite Database
```powershell
python amplicon_recover.py inspect --db recovered_amplicon.db --run-id NANO_COV2_20230815_RUN01
```

Output:
```text
============================================================
SQLITE DATABASE INSPECTION: recovered_amplicon.db
  Total Runs    : 1
  Total Samples : 24
  Primer Schemes: 2
  Tool Metadata : 9
============================================================

Run: NANO_COV2_20230815_RUN01 | Platform: NANOPORE | Instrument: GridION
Date: 2023-08-15 | Source: artic_nanopore_damaged_run.def

Recovered Samples (24):
Barcode      Sample ID       Sample Name     Confidence   Scheme
----------------------------------------------------------------------
barcode01    COV-WA-001      WA-S001         HIGH         V4.1
barcode02    COV-WA-002      WA-S002         HIGH         V4.1
barcode03    COV-WA-003      WA-S003         HIGH         V4.1
...
barcode24    COV-WA-024      WA-S024         HIGH         V4.1
```

### 3. Verify Report Checksum
```powershell
python amplicon_recover.py verify `
    --report audit_report.json `
    --expected-hash f5e6dec7de445e8e9e759607a601f63a7cdc9f7497144d14f743aa93444c6b76
```

Output:
```text
[OK] Checksum verification PASSED: f5e6dec7de445e8e9e759607a601f63a7cdc9f7497144d14f743aa93444c6b76
```

---

## One-Click Demonstration Test

Run the complete end-to-end interactive demo script:
```powershell
python run_demo_test.py
```
This automatically runs recovery, queries SQLite with raw SQL, tests cryptographic verification, simulates a malicious tampering attack to prove tamper detection, and executes CLI commands.

---

## SQLite Database Schema

```mermaid
erDiagram
    RUNS ||--o{ SAMPLES : contains
    RUNS ||--o{ PRIMER_SCHEMES : configures
    RUNS ||--o{ TOOL_METADATA : tracks
    RUNS ||--o{ AUDIT_LOG : certifies
    PRIMER_SCHEMES ||--o{ SAMPLES : targets

    RUNS {
        string run_id PK
        string platform
        string instrument
        string run_date
        string spec_source_path
        string created_at
    }
    PRIMER_SCHEMES {
        int scheme_id PK
        string run_id FK
        string scheme_name
        string version
        string bed_reference
        string reference_genome
    }
    SAMPLES {
        string sample_id PK
        string run_id PK,FK
        string sample_name
        string barcode
        int primer_scheme_id FK
        string fastq_forward
        string fastq_reverse
        string reconciliation_confidence
        string notes
    }
    TOOL_METADATA {
        int id PK
        string run_id FK
        string tool_name
        string version
        string label_key
        string label_value
        string section_source
    }
    AUDIT_LOG {
        int log_id PK
        string run_id FK
        string source_sha256
        string report_sha256
        int samples_recovered
        string created_at
    }
```

---

## Running Tests

Run the full automated test suite with `pytest`:
```powershell
python -m pytest -v
```

All 17 automated tests verify unit and integration behavior across realistic Oxford Nanopore, Illumina paired-end, and corrupted spec fixtures.

---

## License

MIT License. See [LICENSE](LICENSE) for details.
