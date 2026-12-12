"""1:1 face verification: detect, align, embed, compare by cosine similarity."""

from pathlib import Path

import cv2
import numpy as np

from .aligner import align
from .detector import Detector
from .embedder import Embedder
from .errors import FaceError
from .models import ensure_models
from .quality import BRIGHTNESS_RANGE, MIN_FACE_PX, MIN_SHARPNESS, assess

# Match when cosine similarity >= THRESHOLD. Calibrated on LFW (6000 pairs): max impostor 0.244.
THRESHOLD = 0.30
MIN_IMAGE_PX = 16


def confidence_band(similarity, quality=None):
    """Display-only confidence band; the decision itself uses THRESHOLD.

    quality: optional per-face list from compare(). A blurry, dark or overexposed face turns "high" into
    "inconclusive"; that or a small face also turns "low" into "inconclusive", since a poor image can hide
    a real match. The app never shows a confident verdict on an input it has flagged.
    """
    lo, hi = BRIGHTNESS_RANGE
    quality = quality or ()
    poor_image = any(q["sharpness"] < MIN_SHARPNESS or not lo <= q["brightness"] <= hi for q in quality)
    if similarity >= 0.40:
        return "inconclusive" if poor_image else "high"
    if similarity >= 0.20 or poor_image or any(q["face_size"] < MIN_FACE_PX for q in quality):
        return "inconclusive"
    return "low"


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
        img, face = self._upright(img, face)
        aligned = align(img, face["landmarks"])
        if aligned is None:
            raise FaceError("no_face", f"The face in Face {index} could not be aligned.", index)
        return self.embedder.embed(aligned), face["original"], assess(face, aligned, len(faces))

    def _upright(self, img, face):
        """Turn a sideways or upside-down face (no EXIF, e.g. a rotated scan) upright before embedding.

        Returns the image and face to embed; face["original"] holds the box and landmarks in the input
        image's coordinates, for drawing. ArcFace scores drop sharply on faces rotated beyond ~45 degrees.
        """
        lm = np.asarray(face["landmarks"])
        dx, dy = lm[3:].mean(0) - lm[:2].mean(0)  # eyes -> mouth; straight down when upright
        angle = np.degrees(np.arctan2(dx, dy))
        if abs(angle) <= 45:
            return img, {**face, "original": face}
        code = cv2.ROTATE_180 if abs(angle) > 135 else (
            cv2.ROTATE_90_COUNTERCLOCKWISE if angle < 0 else cv2.ROTATE_90_CLOCKWISE)
        turned = cv2.rotate(img, code)
        faces = self.detector.detect(turned)
        if not faces:
            return img, {**face, "original": face}
        h, w = img.shape[:2]

        def back(x, y):  # a point in the turned image -> the input image
            if code == cv2.ROTATE_180:
                return w - 1 - x, h - 1 - y
            if code == cv2.ROTATE_90_CLOCKWISE:  # input (x0, y0) -> (h-1-y0, x0)
                return y, h - 1 - x
            return w - 1 - y, x  # counter-clockwise: input (x0, y0) -> (y0, w-1-x0)

        f = faces[0]
        x1, y1, x2, y2 = f["bbox"]
        corners = np.array([back(x1, y1), back(x2, y2)])
        original = dict(
            bbox=[*corners.min(0).round(1).tolist(), *corners.max(0).round(1).tolist()],
            landmarks=[[round(float(v), 1) for v in back(x, y)] for x, y in f["landmarks"]],
            det_score=f["det_score"],
        )
        return turned, {**f, "original": original}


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
