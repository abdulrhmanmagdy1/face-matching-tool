"""Face matching engine: SCRFD detection + ArcFace verification on onnxruntime."""

from .errors import FaceError
from .matcher import THRESHOLD, FaceMatcher, confidence_band
from .models import ensure_models
from .report import build_report

__all__ = ["FaceMatcher", "FaceError", "ensure_models", "THRESHOLD", "confidence_band", "build_report"]
