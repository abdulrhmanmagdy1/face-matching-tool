# Face Matching Mini Tool

A desktop application that compares two facial images and decides whether they
belong to the same person — **Match** or **No Match**.

## Features
- Select two images (Face 1, Face 2) with side-by-side preview
- Face detection + 1:1 face verification
- Clear Match / No Match decision
- Basic error handling (invalid image / no detectable face)
- *(Pro)* similarity score, detection overlay, image-quality warnings, PDF
  report, webcam capture

## Tech
Python · SCRFD + ArcFace (ONNX) on onnxruntime · customtkinter · OpenCV · Pillow

## Run from source
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python desktop/app_basic.py        # the core tool
python desktop/app_pro.py          # the extended version
```

On the first run from source, the face models (~290 MB, InsightFace
`buffalo_l` pack) are downloaded once to `~/.face-matching-tool/models`.
To use a local copy instead, set `FMT_MODELS_DIR` to a folder containing
`det_10g.onnx` and `w600k_r50.onnx`. Prebuilt releases bundle the models.

Run the tests with `pytest` (see `tests/README.md`).

## Download (prebuilt)
See the latest [Releases](../../releases) for macOS (.dmg) and Windows (.exe),
or the download page.

## Web app
The same engine runs in the browser on desktop and mobile, including camera
capture and the PDF report: `uvicorn web.server:app --port 8000`. See
[web/README.md](web/README.md) for Docker and the HTTP API.

## How it works
image -> face detection + landmarks -> align & crop -> ArcFace embedding ->
cosine distance -> threshold -> decision. The models are pretrained; no training
is required.

## Model license
The pretrained models (SCRFD detector and ArcFace recognizer from the
[InsightFace model zoo](https://github.com/deepinsight/insightface)) are
released for **non-commercial research purposes only**. The MIT license of
this repository covers the source code, not the model weights.

## Project layout
```
core/        matching engine (detector, aligner, embedder, matcher, quality)
desktop/     app_basic.py (spec) · app_pro.py (extended)
web/         FastAPI + static UI (browser app)
packaging/   PyInstaller specs
references/  papers and design notes
```
