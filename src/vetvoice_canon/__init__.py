"""VetVoice canonical data layer.

The runtime application should consume ``drugs_canonical.json`` produced by
this package instead of guessing units from free-text composition at runtime.
"""

from .model import CanonicalDrug, Issue, ConcentrationResult
from .normalize import load_sources, normalize_all, write_canonical, read_canonical

__all__ = [
    "CanonicalDrug",
    "Issue",
    "ConcentrationResult",
    "load_sources",
    "normalize_all",
    "write_canonical",
    "read_canonical",
]
