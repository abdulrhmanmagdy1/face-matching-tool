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
Python · InsightFace (ArcFace) on onnxruntime · customtkinter · OpenCV · Pillow

## Run from source
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python desktop/app_basic.py        # the core tool
python desktop/app_pro.py          # the extended version
```

## Download (prebuilt)
See the latest [Releases](../../releases) for macOS (.dmg) and Windows (.exe),
or the download page.

## Web demo
A phone-friendly demo is in `web/` (FastAPI). See `web/README` once available.

## How it works
image -> face detection + landmarks -> align & crop -> ArcFace embedding ->
cosine distance -> threshold -> decision. The models are pretrained; no training
is required.

## Project layout
```
core/        matching engine (detector, aligner, embedder, matcher, quality)
desktop/     app_basic.py (spec) · app_pro.py (extended)
web/         FastAPI + static UI (phone demo)
packaging/   PyInstaller specs
references/  papers and design notes
```
