"""Locate, download and verify the pretrained ONNX models.

Search order: $FMT_MODELS_DIR -> bundled dir (PyInstaller) -> user cache.
When missing, the InsightFace "buffalo_l" pack is downloaded once and only the
two files used here are extracted.
"""

import contextlib
import hashlib
import http.client
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

from .errors import FaceError

PACK_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"

# file name -> (size in bytes, sha256)
MODELS = {
    "det_10g.onnx": (16923827, "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91"),
    "w600k_r50.onnx": (174383860, "4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43"),
}

DOWNLOAD_FAILED = (
    "Couldn't download the face models (~290 MB). Check your internet connection and try again."
)
DAMAGED = "The downloaded face models are damaged. Please try again."

USER_CACHE = Path.home() / ".face-matching-tool" / "models"


def _candidate_dirs():
    if os.environ.get("FMT_MODELS_DIR"):
        yield Path(os.environ["FMT_MODELS_DIR"])
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        yield Path(sys._MEIPASS) / "models"
    yield USER_CACHE


def _complete(folder):
    # Size check only: hashing ~190 MB on every start is too slow; hashes are checked on download.
    return all(
        (folder / name).is_file() and (folder / name).stat().st_size == size
        for name, (size, _) in MODELS.items()
    )


def find_models_dir():
    """Return the first directory holding both models, or None."""
    return next((d for d in _candidate_dirs() if _complete(d)), None)


def ensure_models(progress_cb=None):
    """Return the models directory, downloading the models if needed.

    progress_cb(fraction) is called with 0..1 during download and 1.0 at the end.
    Raises FaceError("model_missing") when the models cannot be obtained.
    """
    folder = find_models_dir()
    if folder is None:
        folder = Path(os.environ.get("FMT_MODELS_DIR") or USER_CACHE)
        _download(folder, progress_cb)
    if progress_cb:
        progress_cb(1.0)
    return folder


def _download(folder, progress_cb):
    # Fixed partial paths: an interrupted download is overwritten next time instead of piling up.
    pack = folder / ".buffalo_l.zip.part"
    staged = {name: folder / f".{name}.part" for name in MODELS}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(PACK_URL, headers={"User-Agent": "face-matching-tool"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(pack, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                if progress_cb and total:
                    progress_cb(min(done / total, 0.99))
        with zipfile.ZipFile(pack) as zf:
            for name, (size, sha) in MODELS.items():
                member = next(m for m in zf.namelist() if m.rsplit("/", 1)[-1] == name)
                if zf.getinfo(member).file_size != size:
                    raise FaceError("model_missing", DAMAGED, detail=f"{name}: unexpected size in archive")
                with zf.open(member) as src, open(staged[name], "wb") as dst:
                    while chunk := src.read(1 << 20):
                        dst.write(chunk)
                if staged[name].stat().st_size != size or _sha256(staged[name]) != sha:
                    raise FaceError("model_missing", DAMAGED, detail=f"{name}: checksum mismatch")
                os.replace(staged[name], folder / name)
    except FaceError:
        raise
    except (OSError, http.client.HTTPException, zipfile.BadZipFile, StopIteration) as exc:
        raise FaceError("model_missing", DOWNLOAD_FAILED, detail=f"{exc} (models folder: {folder})") from exc
    finally:
        for path in (pack, *staged.values()):
            with contextlib.suppress(OSError):  # e.g. a scanner holding the file on Windows
                path.unlink(missing_ok=True)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()
