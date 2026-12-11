"""Face matching engine: SCRFD detection + ArcFace verification on onnxruntime."""

from .errors import FaceError
from .matcher import THRESHOLD, FaceMatcher
from .models import ensure_models

__all__ = ["FaceMatcher", "FaceError", "ensure_models", "THRESHOLD"]
