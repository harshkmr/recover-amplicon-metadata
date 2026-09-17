# Recover Amplicon Metadata from Apptainer Specs with SQLite

[![Tests](https://img.shields.io/badge/tests-16%20passed-brightgreen.svg)](#testing)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)

Forensic recovery of missing SARS-CoV-2 amplicon run metadata from damaged laboratory registries by parsing Apptainer (Singularity) definition files (`.def`) strictly as plain-text artifacts. Reconciles recovered sample sheets, tool labels, primer bed references, and FASTQ naming evidence into a normalized SQLite database with deterministic cryptographic audit hashes.

---

## Key Features

- **Strictly Static Text Parsing**: Never builds, runs, or interacts with container engines or virtual machines. 100% safe for offline analysis environments.
- **Forensic Evidence Mining**:
  - **Sample-Sheet Fragments**: Discovers CSV/TSV table manifests in shell heredocs (`cat << 'EOF' > ...`) and inline commands.
  - **Tool & Pipeline Labels**: Parses container `%labels` and metadata directives (e.g. ARTIC, Medaka, Pangolin, Nextclade, BWA, iVar).
  - **Primer Scheme Identification**: Normalizes ARTIC (v3, v4, v4.1, v5) and Midnight schemes from BED URLs and paths.
  - **FASTQ Association**: Links forward/reverse reads (`_R1`/`_R2`) and barcode tokens (`barcode01`-`barcode96`, `NB01`-`NB24`) from processing commands.
- **Normalized SQLite Database**: Enforces relational schema with foreign keys and indexes: `runs`, `primer_schemes`, `samples`, `tool_metadata`, and `audit_log`.
- **Reproducible Audit Hashes**: Generates deterministic SHA-256 integrity checksums over canonicalized recovery datasets.
- **Zero External Runtime Dependencies**: Standard-library Python 3.12+ implementation.

---

## Quick Start

### Installation

Clone and install in editable mode:
```powershell
pip install -e .
```

### CLI Commands

#### 1. Recover Metadata into SQLite & Generate Audit Report
```powershell
python -m amplicon_recovery.cli recover `
    --def tests/fixtures/artic_nanopore_damaged_run.def `
    --db recovered_amplicon.db `
    --report audit_report.json
```

Output:
```text
============================================================
FORENSIC AUDIT REPORT — NANO_COV2_20230815_RUN01
============================================================
Source Spec File       : tests/fixtures/artic_nanopore_damaged_run.def
Source Spec SHA-256    : 70898ab9a40bd89e7841035176ea1c67563afa1784d94166b62f74e1c561ab89
Reconciled Hash SHA256 : ...
Total Recovered Samples: 24
Assigned Barcodes      : 24
Primer Schemes         : ARTIC-V4.1, V2019, V4.1
------------------------------------------------------------
Detected Tools & Versions:
  • ARTIC               : 1.2.3
  • Instrument          : detected
  • Maintainer          : detected
  • Medaka              : 1.8.0
  • Nextclade           : 2.14.1
  • Pangolin            : 4.3.1
  • Pipeline            : detected
  • Pipeline_Version    : 3.2.0
  • Platform            : detected
------------------------------------------------------------
Reconciliation Confidence:
  • HIGH                : 24
============================================================
```

#### 2. Inspect the Recovered SQLite Database
```powershell
python -m amplicon_recovery.cli inspect --db recovered_amplicon.db --run-id NANO_COV2_20230815_RUN01
```

#### 3. Verify Report Checksum
```powershell
python -m amplicon_recovery.cli verify --report audit_report.json --expected-hash <sha256>
```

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
        string fastq_r1
        string fastq_r2
        string confidence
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

Run the full pytest suite with offline fixtures:
```powershell
python -m pytest -v
```
