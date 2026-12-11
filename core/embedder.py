"""Face embedding with ArcFace (w600k_r50.onnx) on onnxruntime."""

import cv2
import numpy as np
import onnxruntime as ort


class Embedder:
    def __init__(self, model_path):
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def embed(self, aligned):
        """Return an L2-normalized 512-d embedding for an aligned 112x112 BGR face."""
        blob = cv2.dnn.blobFromImage(aligned, 1 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        vec = self.session.run(None, {self.input_name: blob})[0][0]
        return vec / np.linalg.norm(vec)
