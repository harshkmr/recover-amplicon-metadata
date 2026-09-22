#!/usr/bin/env python
"""
Root entrypoint for Amplicon Recovery CLI.
Enables running the CLI directly without requiring 'pip install -e .' or PYTHONPATH configuration.
"""
import sys
from pathlib import Path

# Add src to sys.path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from amplicon_recovery.cli import main

if __name__ == "__main__":
    sys.exit(main())
