"""Face detection + 5 landmarks with SCRFD (det_10g.onnx) on onnxruntime."""

import cv2
import numpy as np
import onnxruntime as ort

STRIDES = (8, 16, 32)
ANCHORS_PER_CELL = 2


class Detector:
    def __init__(self, model_path, input_size=640, score_thresh=0.5, nms_thresh=0.4):
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = input_size
        self.score_thresh = score_thresh
        self.nms_thresh = nms_thresh
        self._centers = {}

    def detect(self, img):
        """Return faces in a BGR image, largest first.

        Each face: dict(bbox=[x1,y1,x2,y2], landmarks=[[x,y]*5], det_score=float).
        """
        faces = self._detect(img)
        if faces:
            return faces
        # SCRFD misses a face that fills most of the frame (a tight portrait crop: from about 70% of the
        # width). A black border makes the face smaller relative to the input; coordinates are mapped back.
        h, w = img.shape[:2]
        pad = max(h, w) // 2
        padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        for f in (faces := self._detect(padded)):
            x1, y1, x2, y2 = (np.array(f["bbox"]) - pad).clip(0, [w, h, w, h])
            f["bbox"] = [round(float(v), 1) for v in (x1, y1, x2, y2)]
            f["landmarks"] = (np.array(f["landmarks"]) - pad).round(1).tolist()
        return faces

    def _detect(self, img):
        # Letterbox into a square input (pad right/bottom), keeping aspect ratio.
        size = self.input_size
        scale = size / max(img.shape[:2])
        resized = cv2.resize(img, (round(img.shape[1] * scale), round(img.shape[0] * scale)))
        canvas = np.zeros((size, size, 3), np.uint8)
        canvas[: resized.shape[0], : resized.shape[1]] = resized
        blob = cv2.dnn.blobFromImage(canvas, 1 / 128, (size, size), (127.5, 127.5, 127.5), swapRB=True)
        outs = self.session.run(None, {self.input_name: blob})

        scores, boxes, kpss = [], [], []
        n = len(STRIDES)
        for i, stride in enumerate(STRIDES):
            score = outs[i][:, 0]
            keep = score >= self.score_thresh
            if not keep.any():
                continue
            centers = self._anchor_centers(size // stride, stride)[keep]
            dist = outs[i + n][keep] * stride
            kps = outs[i + 2 * n][keep].reshape(-1, 5, 2) * stride
            scores.append(score[keep])
            boxes.append(np.hstack([centers - dist[:, :2], centers + dist[:, 2:]]))
            kpss.append(kps + centers[:, None, :])
        if not scores:
            return []

        scores = np.concatenate(scores)
        boxes = np.concatenate(boxes) / scale
        kpss = np.concatenate(kpss) / scale
        keep = cv2.dnn.NMSBoxes(
            [[x1, y1, x2 - x1, y2 - y1] for x1, y1, x2, y2 in boxes.tolist()],
            scores.tolist(), self.score_thresh, self.nms_thresh,
        )
        keep = np.array(keep).reshape(-1)
        h, w = img.shape[:2]
        faces = [
            dict(
                bbox=np.clip(boxes[k], 0, [w, h, w, h]).round(1).tolist(),
                landmarks=kpss[k].round(1).tolist(),
                det_score=round(float(scores[k]), 4),
            )
            for k in keep
        ]
        faces.sort(key=lambda f: (f["bbox"][2] - f["bbox"][0]) * (f["bbox"][3] - f["bbox"][1]), reverse=True)
        return faces

    def _anchor_centers(self, cells, stride):
        if stride not in self._centers:
            ys, xs = np.mgrid[:cells, :cells]
            centers = np.stack([xs, ys], axis=-1).reshape(-1, 2).astype(np.float32) * stride
            self._centers[stride] = np.repeat(centers, ANCHORS_PER_CELL, axis=0)
        return self._centers[stride]
