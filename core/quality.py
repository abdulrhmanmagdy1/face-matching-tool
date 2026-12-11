"""Per-image quality checks that flag results which may be unreliable."""

import cv2
import numpy as np

MIN_FACE_PX = 50        # shorter bbox side, in source px; ArcFace aligns to 112 px, so 80 flagged ordinary portraits
MIN_SHARPNESS = 60.0    # Laplacian variance of the aligned 112x112 crop
BRIGHTNESS_RANGE = (50, 205)
MAX_YAW_RATIO = 0.25    # nose offset from the eye midpoint, relative to eye distance


def assess(face, aligned, num_faces):
    """Return quality metrics and warnings for one detected face.

    Warnings are lowercase phrases meant to follow a "Face N: " prefix.
    """
    x1, y1, x2, y2 = face["bbox"]
    face_px = int(min(x2 - x1, y2 - y1))
    gray = cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    left_eye, right_eye, nose = np.asarray(face["landmarks"][:3])
    eye_dist = np.linalg.norm(right_eye - left_eye) or 1.0
    yaw = float(abs(nose[0] - (left_eye[0] + right_eye[0]) / 2) / eye_dist)

    warnings = []
    if num_faces > 1:
        warnings.append(f"{num_faces} faces found \u2014 the largest was used")
    if face_px < MIN_FACE_PX:
        warnings.append(f"small face ({face_px} px) \u2014 results may be less reliable")
    if sharpness < MIN_SHARPNESS:
        warnings.append("blurry face \u2014 results may be less reliable")
    if brightness < BRIGHTNESS_RANGE[0]:
        warnings.append("dark face \u2014 results may be less reliable")
    elif brightness > BRIGHTNESS_RANGE[1]:
        warnings.append("overexposed face \u2014 results may be less reliable")
    if yaw > MAX_YAW_RATIO:
        warnings.append("face not frontal \u2014 results may be less reliable")

    return dict(
        face_size=face_px,
        sharpness=round(sharpness, 1),
        brightness=round(brightness, 1),
        yaw_ratio=round(yaw, 3),
        num_faces=num_faces,
        warnings=warnings,
    )
