"""1:1 face verification: detect, align, embed, compare by cosine similarity."""

from pathlib import Path

import cv2
import numpy as np

from .aligner import align
from .detector import Detector
from .embedder import Embedder
from .errors import FaceError
from .models import ensure_models
from .quality import assess

# Match when cosine similarity >= THRESHOLD. Calibrated on LFW (6000 pairs): max impostor 0.244.
THRESHOLD = 0.30
MIN_IMAGE_PX = 16


# Warning prefixes (from quality.assess) that make a "high" band misleading.
UNRELIABLE = ("blurry", "dark", "overexposed")


def confidence_band(similarity, quality=None):
    """Display-only confidence band; the decision itself uses THRESHOLD.

    quality: optional per-face list from compare(); a blur or brightness
    warning on any face caps "high" at "inconclusive".
    """
    if similarity >= 0.40:
        unreliable = any(w.startswith(UNRELIABLE) for q in quality or () for w in q["warnings"])
        return "inconclusive" if unreliable else "high"
    return "inconclusive" if similarity >= 0.20 else "low"


class FaceMatcher:
    def __init__(self, progress_cb=None):
        """Load the models once (downloading them first if missing)."""
        folder = ensure_models(progress_cb)
        try:
            self.detector = Detector(folder / "det_10g.onnx")
            self.embedder = Embedder(folder / "w600k_r50.onnx")
        except Exception as exc:  # onnxruntime raises its own types (e.g. InvalidProtobuf)
            raise FaceError(
                "model_missing",
                "The face models are damaged. Delete the models folder and restart to download them again.",
                detail=f"models folder: {folder}",
            ) from exc
        self.threshold = THRESHOLD

    def compare(self, image1, image2):
        """Compare two images (file paths or BGR ndarrays) and return the decision.

        Returns dict(match, similarity, distance, threshold, faces, quality).
        Raises FaceError("invalid_image" | "no_face", ..., index=1|2).
        """
        results = [self._analyze(img, i) for i, img in enumerate((image1, image2), start=1)]
        cosine = float(np.dot(results[0][0], results[1][0]))
        similarity = max(cosine, 0.0)
        return dict(
            match=similarity >= self.threshold,
            similarity=round(similarity, 4),
            distance=round(1.0 - cosine, 4),
            threshold=self.threshold,
            faces=[r[1] for r in results],
            quality=[r[2] for r in results],
        )

    def _analyze(self, image, index):
        img = load_image(image, index)
        faces = self.detector.detect(img)
        if not faces:
            raise FaceError("no_face", f"No face detected in Face {index}.", index)
        face = faces[0]  # largest
        aligned = align(img, face["landmarks"])
        if aligned is None:
            raise FaceError("no_face", f"The face in Face {index} could not be aligned.", index)
        return self.embedder.embed(aligned), face, assess(face, aligned, len(faces))


def load_image(image, index):
    """Return a 3-channel BGR uint8 image from a path or ndarray."""
    if isinstance(image, (str, Path)):
        try:
            # np.fromfile + imdecode handles non-ASCII paths on Windows, unlike cv2.imread.
            img = cv2.imdecode(np.fromfile(str(image), np.uint8), cv2.IMREAD_COLOR)
        except (OSError, cv2.error):  # cv2.error: empty file
            img = None
    elif isinstance(image, np.ndarray) and image.size and image.dtype == np.uint8:
        if image.ndim == 2:
            img = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        elif image.ndim == 3 and image.shape[2] == 4:
            img = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
        elif image.ndim == 3 and image.shape[2] == 3:
            img = image
        else:
            img = None
    else:
        img = None
    if img is None:
        if isinstance(image, (str, Path)) and Path(image).is_file() and Path(image).stat().st_size:
            message = f"Face {index} is an unsupported or damaged image. Use JPEG, PNG, BMP, TIFF or WebP."
        else:
            message = f"Face {index} could not be read as a picture."
        raise FaceError("invalid_image", message, index)
    if min(img.shape[:2]) < MIN_IMAGE_PX:
        raise FaceError("invalid_image", f"Face {index} is too small (minimum {MIN_IMAGE_PX} px).", index)
    return img
