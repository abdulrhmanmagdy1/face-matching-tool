"""Web app: FastAPI backend reusing core/ plus a static, phone-friendly UI.

Run from the repository root:
    uvicorn web.server:app --host 0.0.0.0 --port 8000
"""

import hashlib
import io
import os
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from starlette.concurrency import run_in_threadpool

from core import FaceError, FaceMatcher, build_report, confidence_band

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a small compressed file can still decode to gigabytes
MAX_BODY_BYTES = 21 * 1024 * 1024  # two images plus multipart overhead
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


api = FastAPI(title="Face Matching Tool", lifespan=lifespan, docs_url=None, redoc_url=None)


@api.exception_handler(FaceError)
async def face_error_handler(_request: Request, exc: FaceError):
    status = 503 if exc.code == "model_missing" else 422
    return JSONResponse({"code": exc.code, "message": exc.message, "face": exc.index}, status_code=status)


async def read_image(upload: UploadFile, index):
    """Validate one upload and return its bytes (decoded later, under the lock)."""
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
    return data


def decode(data, index):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)  # applies EXIF orientation
    if img is None:
        raise FaceError("invalid_image", f"Face {index}: the file could not be read as an image.", index)
    return img


def analyze(data1, data2, report=False, labels=None):
    """Decode, compare and optionally render the PDF, all under the lock so peak memory stays bounded."""
    if state["matcher"] is None:
        err = state["error"]
        if err:
            raise FaceError(err.code, err.message)
        raise FaceError("model_missing", "The face models are still loading.")
    with lock:
        img1, img2 = decode(data1, 1), decode(data2, 2)
        result = state["matcher"].compare(img1, img2)
        result["band"] = confidence_band(result["similarity"], result["quality"])
        if not report:
            return result
        fd, out = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        try:
            hashes = [("file", hashlib.sha256(d).hexdigest()) for d in (data1, data2)]  # verifiable against the uploaded file
            build_report(result, img1, img2, out, labels, hashes)
            return Path(out).read_bytes()
        finally:
            os.remove(out)  # nothing about the request outlives it on disk


@api.get("/healthz")
def healthz():
    if state["matcher"] is None:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


@api.post("/api/compare")
async def compare(face1: UploadFile = File(...), face2: UploadFile = File(...)):
    data1, data2 = await read_image(face1, 1), await read_image(face2, 2)
    return await run_in_threadpool(analyze, data1, data2)


@api.post("/api/report")
async def report(face1: UploadFile = File(...), face2: UploadFile = File(...)):
    data1, data2 = await read_image(face1, 1), await read_image(face2, 2)
    labels = (f"File: {face1.filename or 'upload 1'}", f"File: {face2.filename or 'upload 2'}")
    pdf = await run_in_threadpool(analyze, data1, data2, True, labels)
    return Response(
        pdf, media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="face-comparison-report.pdf"'},
    )


api.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")


class BodyTooLarge(Exception):
    pass


class LimitBody:
    """Answer 413 before an oversized body is spooled: checks Content-Length, then counts chunked bytes."""

    def __init__(self, inner, limit):
        self.inner, self.limit = inner, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > self.limit:
            return await self.reject(send)
        received, over = 0, False

        async def counted_receive():
            nonlocal received, over
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.limit:
                over = True
                raise BodyTooLarge
            return message

        async def guarded_send(message):
            if not over:  # drop whatever error the inner app makes of the aborted body
                await send(message)

        try:
            await self.inner(scope, counted_receive, guarded_send)
        except BodyTooLarge:
            pass
        except Exception:
            if not over:
                raise
        if over:
            await self.reject(send)

    @staticmethod
    async def reject(send):
        response = JSONResponse({"code": "too_large", "message": "The upload is too large.", "face": None}, 413)
        await response({"type": "http"}, None, send)


app = LimitBody(api, MAX_BODY_BYTES)
