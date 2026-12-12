from pathlib import Path

import numpy as np
import pytest

from core import FaceError, FaceMatcher, models

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="module")
def matcher():
    try:
        return FaceMatcher()  # downloads the models on first run
    except FaceError as exc:
        pytest.skip(f"models unavailable (offline?): {exc}")


def test_invalid_image(matcher, tmp_path):
    bogus = tmp_path / "not_an_image.jpg"
    bogus.write_text("hello")
    with pytest.raises(FaceError) as err:
        matcher.compare(DATA / "obama_2009.jpg", bogus)
    assert (err.value.code, err.value.index) == ("invalid_image", 2)


def test_empty_missing_file_and_bad_array(matcher, tmp_path):
    empty = tmp_path / "empty.jpg"
    empty.touch()
    for bad in (empty, DATA / "missing.jpg", np.zeros((4, 4), np.float32)):
        with pytest.raises(FaceError) as err:
            matcher.compare(bad, DATA / "obama_2009.jpg")
        assert (err.value.code, err.value.index) == ("invalid_image", 1)


def test_no_face(matcher):
    blank = np.full((240, 240, 3), 200, np.uint8)
    with pytest.raises(FaceError) as err:
        matcher.compare(DATA / "obama_2009.jpg", blank)
    assert (err.value.code, err.value.index) == ("no_face", 2)


def test_same_person(matcher):
    r = matcher.compare(DATA / "obama_2009.jpg", DATA / "obama_2012.jpg")
    assert r["match"] and r["similarity"] > 0.6
    assert set(r) == {"match", "similarity", "distance", "threshold", "faces", "quality"}
    face = r["faces"][0]
    assert len(face["bbox"]) == 4 and len(face["landmarks"]) == 5 and 0 < face["det_score"] <= 1
    assert r["quality"][0]["warnings"] == []


def test_different_person(matcher):
    r = matcher.compare(DATA / "obama_2009.jpg", DATA / "biden_2021.jpg")
    assert not r["match"] and r["similarity"] < r["threshold"]


def test_tight_crop_face_fills_frame(matcher):
    """A face filling the frame (a tight portrait crop) is still found, in original coordinates."""
    import cv2

    img = cv2.imread(str(DATA / "obama_2012.jpg"))
    x1, y1, x2, y2 = matcher.detector.detect(img)[0]["bbox"]
    crop = np.ascontiguousarray(img[int(y1):int(y2), int(x1):int(x2)])  # face box only: ~100% of the width
    r = matcher.compare(DATA / "obama_2009.jpg", crop)
    assert r["match"]
    h, w = crop.shape[:2]
    bx1, by1, bx2, by2 = r["faces"][1]["bbox"]
    assert 0 <= bx1 < bx2 <= w and 0 <= by1 < by2 <= h
    assert not matcher.compare(DATA / "biden_2021.jpg", crop)["match"]


@pytest.mark.parametrize("turn", ["ROTATE_90_CLOCKWISE", "ROTATE_180", "ROTATE_90_COUNTERCLOCKWISE"])
def test_sideways_and_upside_down_face(matcher, turn):
    """A rotated photo without EXIF scores like the upright one; the box stays in the input's coordinates."""
    import cv2

    upright = matcher.compare(DATA / "obama_2012.jpg", DATA / "obama_2009.jpg")
    img = cv2.rotate(cv2.imread(str(DATA / "obama_2009.jpg")), getattr(cv2, turn))
    r = matcher.compare(DATA / "obama_2012.jpg", img)
    assert r["match"] and abs(r["similarity"] - upright["similarity"]) < 0.02
    h, w = img.shape[:2]
    x1, y1, x2, y2 = r["faces"][1]["bbox"]
    assert 0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h
    assert not matcher.compare(DATA / "biden_2021.jpg", img)["match"]


def test_ndarray_input_and_largest_face(matcher):
    import cv2

    a = cv2.imread(str(DATA / "obama_2009.jpg"))
    b = cv2.imread(str(DATA / "biden_2021.jpg"))
    h = min(a.shape[0], b.shape[0])
    group = np.hstack([a[:h], b[:h]])
    r = matcher.compare(group, DATA / "obama_2012.jpg")
    assert r["match"] and r["quality"][0]["num_faces"] == 2 and r["quality"][0]["warnings"]


def test_model_missing_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("FMT_MODELS_DIR", str(tmp_path))
    monkeypatch.setattr(models, "USER_CACHE", tmp_path)
    monkeypatch.setattr(models, "PACK_URL", "http://127.0.0.1:9/buffalo_l.zip")
    leftover = tmp_path / ".buffalo_l.zip.part"
    leftover.write_bytes(b"partial")  # as if a previous download was killed
    with pytest.raises(FaceError) as err:
        models.ensure_models()
    e = err.value
    assert (e.code, e.index) == ("model_missing", None)
    assert e.message == models.DOWNLOAD_FAILED and str(tmp_path) in e.detail
    assert list(tmp_path.iterdir()) == []  # no partial files left behind


def test_confidence_band_boundaries():
    from core import confidence_band

    assert [confidence_band(s) for s in (0.0, 0.1999, 0.20, 0.3999, 0.40, 1.0)] == [
        "low", "low", "inconclusive", "inconclusive", "high", "high",
    ]


def test_confidence_band_capped_by_quality():
    import numpy as np

    from core import confidence_band
    from core.quality import assess

    face = {"bbox": [0, 0, 40, 40], "landmarks": [[30, 40], [70, 40], [50, 60]]}  # small but frontal
    noise = np.random.default_rng(0).integers(78, 178, (112, 112, 3), dtype=np.uint8)  # sharp, mid-grey
    ok = assess(face, noise, 1)
    dark, bright = assess(face, noise // 4, 1), assess(face, 255 - noise // 4, 1)
    blurry = assess(face, np.full((112, 112, 3), 128, np.uint8), 1)
    assert ok["warnings"] == ["small face (40 px) \u2014 results may be less reliable"]
    assert confidence_band(0.62, [ok, ok]) == "high"
    for bad in (dark, bright, blurry):
        assert confidence_band(0.62, [ok, bad]) == "inconclusive"
    assert confidence_band(0.10, [dark, ok]) == "inconclusive"  # a poor image can hide a real match
    assert confidence_band(0.10, [ok, ok]) == "inconclusive"  # ok is a small (40 px) face
    sharp_big = {**ok, "face_size": 120}
    assert confidence_band(0.10, [sharp_big, sharp_big]) == "low"


def test_build_report_writes_pdf(matcher, tmp_path):
    import cv2

    from core import build_report

    a, b = DATA / "obama_2009.jpg", cv2.imread(str(DATA / "obama_2012.jpg"))
    out = build_report(matcher.compare(a, b), a, b, tmp_path / "report.pdf")
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page") - data.count(b"/Type /Pages") == 1


def test_build_report_large_image_stays_small(matcher, tmp_path):
    import cv2

    from core import build_report

    big = cv2.resize(cv2.imread(str(DATA / "obama_2009.jpg")), (4400, 6000), interpolation=cv2.INTER_CUBIC)
    out = build_report(matcher.compare(big, DATA / "obama_2012.jpg"), big, DATA / "obama_2012.jpg", tmp_path / "big.pdf")
    assert out.stat().st_size < 2_000_000


def test_unsupported_format_and_too_small(matcher, tmp_path):
    import cv2

    ico = tmp_path / "icon.ico"
    ico.write_bytes(b"\x00\x00\x01\x00" + bytes(60))
    tiny = tmp_path / "tiny.png"
    cv2.imwrite(str(tiny), np.zeros((15, 12, 3), np.uint8))
    for bad, words in ((ico, "unsupported"), (tiny, "too small")):
        with pytest.raises(FaceError) as err:
            matcher.compare(bad, DATA / "obama_2009.jpg")
        assert (err.value.code, err.value.index) == ("invalid_image", 1) and words in err.value.message


def _pdf_text(data):
    """Concatenate the decoded content streams (ASCII85 + Flate) of a reportlab PDF."""
    import base64
    import re
    import zlib

    out = b""
    for raw in re.findall(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            out += zlib.decompress(base64.a85decode(raw.strip().removesuffix(b"~>")))
        except ValueError:
            pass  # zlib.error and binascii.Error are ValueError subclasses
    return out


def test_report_names_inputs_and_tool(matcher, tmp_path):
    import cv2

    from core import __version__, build_report

    a, b = DATA / "obama_2009.jpg", cv2.imread(str(DATA / "obama_2012.jpg"))
    r = matcher.compare(a, b)
    text = _pdf_text(build_report(r, a, b, tmp_path / "r.pdf").read_bytes())
    assert b"File: obama_2009.jpg" in text and b"Camera snapshot" in text
    assert f"Face Matching Tool v{__version__}".encode() in text
    assert f"{r['similarity']:.1%}".encode() in text
    text = _pdf_text(build_report(r, a, b, tmp_path / "l.pdf", labels=("File: up1.png", "File: up2.png")).read_bytes())
    assert b"File: up1.png" in text and b"File: up2.png" in text


def test_report_hides_names_the_pdf_font_cannot_draw():
    from core.report import _latin

    assert _latin("File: café.jpg") == "File: café.jpg"
    assert _latin("File: \u0635\u0648\u0631\u0629 \u0634\u062e\u0635\u064a\u0629.jpg") == "File: (name not shown).jpg"
    assert _latin("File: \u0635\u0648\u0631\u0629.\u062c\u0628\u062c") == "File: (name not shown)"
