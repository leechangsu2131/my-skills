"""Compatibility import for the shared Clova implementation."""
from pathlib import Path
import importlib.util
import sys

_path = Path(__file__).resolve().parents[1] / "util-transcribe" / "clova.py"
_spec = importlib.util.spec_from_file_location("my_skills_util_transcribe_clova", _path)
if not _spec or not _spec.loader:
    raise ImportError(f"Clova implementation not found: {_path}")
_impl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_impl)
sys.modules[__name__] = _impl
