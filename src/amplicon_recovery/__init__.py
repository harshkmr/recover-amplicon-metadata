"""
Amplicon Recovery - Forensic extraction of SARS-CoV-2 run metadata from Apptainer specs.
"""

from amplicon_recovery.audit import AuditEngine
from amplicon_recovery.cli import recover_metadata
from amplicon_recovery.database import AmpliconDatabase
from amplicon_recovery.parser import ApptainerParser, ApptainerSpec

__version__ = "0.5.0"

__all__ = [
    "recover_metadata",
    "AmpliconDatabase",
    "ApptainerParser",
    "ApptainerSpec",
    "AuditEngine",
]
