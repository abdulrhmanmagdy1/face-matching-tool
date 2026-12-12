import sys
from pathlib import Path
from unittest import mock

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "desktop"))
app_basic = pytest.importorskip("app_basic")  # needs customtkinter

DATA = Path(__file__).parent / "data"


@pytest.fixture
def app():
    with mock.patch.object(app_basic.App, "load_models"):  # no models needed for selection
        try:
            app = app_basic.App()
        except Exception as exc:  # tkinter.TclError without a display
            pytest.skip(f"no display: {exc}")
    yield app
    app.destroy()


def pick(app, i, path):
    with mock.patch.object(app_basic.filedialog, "askopenfilename", return_value=str(path)):
        app.select(i)


def test_too_large_replaces_stale_error(app, monkeypatch):
    pick(app, 0, DATA / "obama_2009.jpg")
    app.show_error("Face 1 is an unsupported or damaged image.")  # left by an earlier compare
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)  # the test photo now exceeds Pillow's bomb limit
    pick(app, 0, DATA / "obama_2012.jpg")
    assert "too large" in app.detail.cget("text")
    assert app.panels[0].image == str(DATA / "obama_2009.jpg")  # previous image kept


def test_bad_pick_keeps_result_on_screen(app, monkeypatch):
    for i in (0, 1):
        pick(app, i, DATA / "obama_2009.jpg")
    app.show_result({"match": True, "similarity": 0.9, "threshold": 0.3, "distance": 0.1, "quality": [], "faces": []})
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    pick(app, 1, DATA / "obama_2012.jpg")
    assert app.verdict.cget("text") == "Match"
    assert "previous image kept" in app.panels[1].name.cget("text")
