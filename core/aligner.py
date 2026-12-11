"""Align a face to the standard 112x112 ArcFace template using its 5 landmarks."""

import cv2
import numpy as np

# Reference landmark positions (eyes, nose tip, mouth corners) used to train ArcFace.
ARCFACE_TEMPLATE = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def align(img, landmarks, size=112):
    """Warp the face with a similarity transform; None if landmarks are degenerate."""
    matrix, _ = cv2.estimateAffinePartial2D(np.asarray(landmarks, np.float32), ARCFACE_TEMPLATE, method=cv2.LMEDS)
    if matrix is None:
        return None
    return cv2.warpAffine(img, matrix, (size, size), borderValue=0)
