"""Face matching engine: SCRFD detection + ArcFace verification on onnxruntime."""

__version__ = "1.1.0"  # defined before the imports below: report.py reads it

from .errors import FaceError
from .matcher import THRESHOLD, FaceMatcher, confidence_band
from .models import ensure_models
from .report import build_report

__all__ = ["FaceMatcher", "FaceError", "ensure_models", "THRESHOLD", "confidence_band", "build_report", "__version__"]
