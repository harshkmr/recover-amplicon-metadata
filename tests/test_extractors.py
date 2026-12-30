from amplicon_recovery.extractors.fastq import FastqEvidenceExtractor
from amplicon_recovery.extractors.labels import ToolLabelExtractor
from amplicon_recovery.extractors.primers import PrimerSchemeExtractor
from amplicon_recovery.extractors.samplesheet import SampleSheetExtractor
from amplicon_recovery.parser import ApptainerParser


SPEC_NANOPORE = """Bootstrap: docker
From: ontresearch/artic:1.2.1

%labels
    Author bio-core
    Pipeline ARTIC-Nanopore-SARS-CoV-2
    Pipeline_Version 2.3.0
    Tool_ARTIC 1.2.1
    Tool_Medaka 1.7.2
    Tool_Pangolin 4.3.1
    Tool_Nextclade 2.14.0

%environment
    export RUN_ID=NANO_COV_20230901
    export PRIMER_SCHEME=ARTIC/V4.1

%post
    # Download bed
    mkdir -p /opt/primers/nCoV-2019/V4.1
    wget -O /opt/primers/nCoV-2019/V4.1/nCoV-2019.primer.bed https://raw.githubusercontent.com/artic-network/primer-schemes/master/nCoV-2019/V4.1/nCoV-2019.primer.bed

    # Embedded samplesheet
    cat << 'EOF' > /data/samplesheet.csv
sample_id,barcode,primer_scheme
PATIENT-001,barcode01,ARTIC-V4.1
PATIENT-002,barcode02,ARTIC-V4.1
PATIENT-003,barcode03,ARTIC-V4.1
EOF

    # Align reads
    for bc in barcode01 barcode02 barcode03; do
        artic minion --medaka --normalise 200 /opt/primers/nCoV-2019/V4.1 \\
            --read-file /fastqs/run_${bc}.fastq.gz \\
            "COVID19_${bc}"
    done
"""

SPEC_ILLUMINA = """Bootstrap: docker
From: ubuntu:20.04

%labels
    Tool_BWA 0.7.17
    Tool_iVar 1.3.1
    Tool_Samtools 1.15

%post
    # Bed download
    curl -sL -o /schemes/artic_v3.bed https://github.com/artic-network/primer-schemes/raw/master/nCoV-2019/V3/nCoV-2019.primer.bed

    cat <<EOF > /metadata/run_samples.tsv
Sample_Name\tIndex_Barcode\tAssay
SAMPLE_S1\tBC01\tIllumina-PE
SAMPLE_S2\tBC02\tIllumina-PE
EOF

    bwa mem -t 8 ref.fa raw/SAMPLE_S1_R1_001.fastq.gz raw/SAMPLE_S1_R2_001.fastq.gz | samtools sort -o S1.bam
"""


def test_samplesheet_extractor():
    spec = ApptainerParser.parse_text(SPEC_NANOPORE)
    samples = SampleSheetExtractor.extract(spec)
    assert len(samples) == 3
    assert samples[0].sample_id == "PATIENT-001"
    assert samples[0].barcode == "barcode01"
    assert samples[0].primer_scheme_hint == "ARTIC-V4.1"

    # Test TSV extraction with alternative headers
    spec_illumina = ApptainerParser.parse_text(SPEC_ILLUMINA)
    samples_illumina = SampleSheetExtractor.extract(spec_illumina)
    assert len(samples_illumina) == 2
    assert samples_illumina[0].sample_name == "SAMPLE_S1"
    assert samples_illumina[0].barcode == "BC01"


def test_tool_label_extractor():
    spec = ApptainerParser.parse_text(SPEC_NANOPORE)
    labels = ToolLabelExtractor.extract(spec)
    assert len(labels) >= 4
    tool_names = {l.tool_name.lower(): l.version for l in labels}
    assert "artic" in tool_names
    assert tool_names["artic"] == "1.2.1"
    assert "medaka" in tool_names
    assert tool_names["medaka"] == "1.7.2"
    assert "pangolin" in tool_names
    assert tool_names["pangolin"] == "4.3.1"


def test_primer_scheme_extractor():
    spec = ApptainerParser.parse_text(SPEC_NANOPORE)
    schemes = PrimerSchemeExtractor.extract(spec)
    assert len(schemes) >= 1
    assert any("V4.1" in s.version for s in schemes)
    assert any("ARTIC" in s.scheme_name for s in schemes)
    assert all(s.version != "V2019" for s in schemes)

    spec_illumina = ApptainerParser.parse_text(SPEC_ILLUMINA)
    schemes_illumina = PrimerSchemeExtractor.extract(spec_illumina)
    assert any("V3" in s.version for s in schemes_illumina)
    assert all(s.version != "V2019" for s in schemes_illumina)


def test_primer_scheme_excludes_ncov_2019_year_false_positive():
    raw = """%post
    mkdir -p /opt/artic-ncov2019/primer_schemes/nCoV-2019/V4.1
    wget -O /opt/artic-ncov2019/primer_schemes/nCoV-2019/V4.1/nCoV-2019.primer.bed \\
        https://raw.githubusercontent.com/artic-network/primer-schemes/master/nCoV-2019/V4.1/nCoV-2019.primer.bed
    echo "ref ncov-2019"
    """
    spec = ApptainerParser.parse_text(raw)
    schemes = PrimerSchemeExtractor.extract(spec)
    versions = {s.version for s in schemes}
    assert versions == {"V4.1"}


def test_fastq_evidence_extractor():
    spec = ApptainerParser.parse_text(SPEC_NANOPORE)
    evidence = FastqEvidenceExtractor.extract(spec)
    assert len(evidence) >= 1
    # Check that barcode patterns or file paths were found
    bc_found = {e.barcode for e in evidence if e.barcode}
    assert "barcode01" in bc_found or "barcode02" in bc_found

    spec_illumina = ApptainerParser.parse_text(SPEC_ILLUMINA)
    evidence_illumina = FastqEvidenceExtractor.extract(spec_illumina)
    pairs = {e.read_pair for e in evidence_illumina if e.read_pair}
    assert "R1" in pairs and "R2" in pairs
