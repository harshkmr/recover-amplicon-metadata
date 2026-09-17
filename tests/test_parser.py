from amplicon_recovery.parser import ApptainerParser


SAMPLE_SPEC = """Bootstrap: docker
From: ubuntu:22.04

%labels
    Author lab-user
    Pipeline ARTIC-SARS-CoV-2
    Version 1.0.0

%environment
    export RUN_ID=RUN_2023_01
    export PRIMER_DIR=/opt/primers

%post
    mkdir -p /data
    cat << 'EOF' > /data/samples.csv
sample_id,barcode,sample_name
SAM01,barcode01,Patient1
SAM02,barcode02,Patient2
EOF

    cat <<EOF > /data/config.txt
run_mode=fast
scheme=ARTIC/V4.1
EOF

    echo "Finished post install"

%runscript
    python -m pipeline.run
"""


def test_parser_sections():
    spec = ApptainerParser.parse_text(SAMPLE_SPEC, source_name="test.def")
    assert spec.headers.get("Bootstrap") == "docker"
    assert spec.headers.get("From") == "ubuntu:22.04"
    assert "labels" in spec.sections
    assert "environment" in spec.sections
    assert "post" in spec.sections
    assert "runscript" in spec.sections


def test_parser_heredocs():
    spec = ApptainerParser.parse_text(SAMPLE_SPEC, source_name="test.def")
    assert len(spec.heredocs) == 2

    # First heredoc
    h1 = spec.heredocs[0]
    assert h1.target_path == "/data/samples.csv"
    assert h1.delimiter == "EOF"
    assert "sample_id,barcode,sample_name" in h1.content
    assert "SAM01,barcode01,Patient1" in h1.content

    # Second heredoc
    h2 = spec.heredocs[1]
    assert h2.target_path == "/data/config.txt"
    assert "scheme=ARTIC/V4.1" in h2.content


def test_parser_handles_comments_and_empty_sections():
    raw = """# Comment line
Bootstrap: localimage
From: /base.sif

%labels
    # Empty comment in labels
    
%help
    This is help text.
"""
    spec = ApptainerParser.parse_text(raw, source_name="minimal.def")
    assert spec.headers.get("Bootstrap") == "localimage"
    assert "help" in spec.sections
    assert "This is help text." in spec.sections["help"].raw_text
