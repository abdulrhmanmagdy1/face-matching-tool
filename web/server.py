"""Web app: FastAPI backend reusing core/ plus a static, phone-friendly UI.

Run from the repository root:
    uvicorn web.server:app --host 0.0.0.0 --port 8000
"""

import io
import os
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from core import FaceError, FaceMatcher, build_report, confidence_band

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a small compressed file can still decode to gigabytes
# Generic types are allowed because some mobile browsers send no type; decoding is the real check.
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/bmp", "application/octet-stream", "", None}
STATIC_DIR = Path(__file__).parent / "static"

state = {"matcher": None, "error": None}
lock = threading.Lock()  # onnxruntime sessions are shared; one comparison at a time keeps memory flat


@asynccontextmanager
async def lifespan(_app):
    try:
        state["matcher"] = FaceMatcher()
    except FaceError as exc:
        state["error"] = exc  # served as 503 so /healthz and the UI can explain it
    yield


app = FastAPI(title="Face Matching Tool", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.exception_handler(FaceError)
async def face_error_handler(_request: Request, exc: FaceError):
    status = 503 if exc.code == "model_missing" else 422
    return JSONResponse({"code": exc.code, "message": exc.message, "face": exc.index}, status_code=status)


async def read_image(upload: UploadFile, index):
    """Validate one upload and decode it to a BGR ndarray."""
    if upload.content_type not in IMAGE_TYPES:
        raise FaceError("invalid_image", f"Face {index}: use a JPEG, PNG, WebP or BMP image.", index)
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise FaceError("invalid_image", f"Face {index}: the image is larger than 10 MB.", index)
    unreadable = FaceError("invalid_image", f"Face {index}: the file could not be read as an image.", index)
    try:
        with Image.open(io.BytesIO(data)) as header:  # reads the size only, without decoding pixels
            too_large = header.width * header.height > MAX_PIXELS
    except Image.DecompressionBombError:
        too_large = True
    except Exception:  # Pillow raises several types for non-images
        raise unreadable from None
    if too_large:
        raise FaceError("invalid_image", f"Face {index}: the image is larger than 50 megapixels.", index)
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)  # applies EXIF orientation
    if img is None:
        raise unreadable
    return img


def run_compare(img1, img2):
    if state["matcher"] is None:
        raise state["error"] or FaceError("model_missing", "The face models are still loading.")
    with lock:
        result = state["matcher"].compare(img1, img2)
    result["band"] = confidence_band(result["similarity"])
    return result


@app.get("/healthz")
def healthz():
    if state["matcher"] is None:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


@app.post("/api/compare")
async def compare(face1: UploadFile = File(...), face2: UploadFile = File(...)):
    img1, img2 = await read_image(face1, 1), await read_image(face2, 2)
    return await run_in_threadpool(run_compare, img1, img2)


@app.post("/api/report")
async def report(face1: UploadFile = File(...), face2: UploadFile = File(...)):
    img1, img2 = await read_image(face1, 1), await read_image(face2, 2)
    result = await run_in_threadpool(run_compare, img1, img2)
    fd, out = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        await run_in_threadpool(build_report, result, img1, img2, out)
    except Exception:
        os.remove(out)
        raise
    return FileResponse(
        out, media_type="application/pdf", filename="face-comparison-report.pdf",
        background=BackgroundTask(os.remove, out),
    )


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
