import hashlib
from pathlib import Path

import cv2
import numpy as np
import pytest

pytest.importorskip("httpx")  # required by FastAPI's TestClient
from fastapi.testclient import TestClient  # noqa: E402

from web.server import app, state  # noqa: E402

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # runs the lifespan, which loads the models
        if state["matcher"] is None:
            pytest.skip(f"models unavailable (offline?): {state['error']}")
        yield c


def upload(*paths_or_bytes):
    files = {}
    for i, item in enumerate(paths_or_bytes, start=1):
        data = item.read_bytes() if isinstance(item, Path) else item
        files[f"face{i}"] = (f"face{i}.jpg", data, "image/jpeg")
    return files


def test_compare_match(client):
    res = client.post("/api/compare", files=upload(DATA / "obama_2009.jpg", DATA / "obama_2012.jpg"))
    assert res.status_code == 200
    r = res.json()
    assert r["match"] and r["band"] == "high"
    assert {"similarity", "distance", "threshold", "faces", "quality"} <= set(r)


def test_compare_no_face(client):
    blank = cv2.imencode(".jpg", np.full((240, 240, 3), 200, np.uint8))[1].tobytes()
    res = client.post("/api/compare", files=upload(DATA / "obama_2009.jpg", blank))
    assert res.status_code == 422
    assert res.json()["code"] == "no_face" and res.json()["face"] == 2


def test_compare_rejects_non_image(client):
    res = client.post("/api/compare", files=upload(b"not an image", DATA / "obama_2012.jpg"))
    assert res.status_code == 422
    assert (res.json()["code"], res.json()["face"]) == ("invalid_image", 1)


def test_compare_rejects_huge_image(client):
    huge = cv2.imencode(".png", np.zeros((8000, 7000), np.uint8))[1].tobytes()  # 56 MP, ~66 KB
    res = client.post("/api/compare", files=upload(DATA / "obama_2009.jpg", huge))
    assert res.status_code == 422 and "50 megapixels" in res.json()["message"]


def test_healthz_and_index(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert "Face Matching Tool" in client.get("/").text


def test_report_pdf(client):
    res = client.post("/api/report", files=upload(DATA / "obama_2009.jpg", DATA / "obama_2012.jpg"))
    assert res.status_code == 200 and res.content.startswith(b"%PDF")


def test_report_labels_uploads_by_filename(client, monkeypatch):
    import web.server as server

    seen = {}
    real = server.build_report

    def spy(*args):
        seen["labels"], seen["hashes"] = args[4], args[5]
        return real(*args)

    monkeypatch.setattr(server, "build_report", spy)
    res = client.post("/api/report", files=upload(DATA / "obama_2009.jpg", DATA / "obama_2012.jpg"))
    assert res.status_code == 200 and seen["labels"] == ("File: face1.jpg", "File: face2.jpg")
    assert seen["hashes"][0] == ("file", hashlib.sha256((DATA / "obama_2009.jpg").read_bytes()).hexdigest())


def test_oversized_body_rejected_early(client):
    res = client.post("/api/compare", files=upload(b"0" * (22 * 1024 * 1024), DATA / "obama_2012.jpg"))
    assert res.status_code == 413 and res.json()["code"] == "too_large"
