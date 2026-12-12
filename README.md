# Face Matching Tool

A desktop application that compares two face photos and decides whether they
show the same person: **Match** or **No Match**. Once the face models are in
place, everything runs offline on your machine. The same engine is also
available as a web app.

![Face Matching Tool comparing two photos](docs/screenshot.jpg)

## Download

The desktop app comes in two editions, each for macOS and Windows:

- **Basic** — the core app: select two face images, preview them side by side
  and get a Match / No Match decision, with clear errors for unusable images.
- **Pro** — everything in Basic, plus a confidence band, face box and landmarks,
  image-quality warnings, camera capture and a PDF report (see [Features](#features)).

| Platform | Basic | Pro | Notes |
|---|---|---|---|
| macOS (Apple silicon) | [FaceMatchingTool-mac.dmg](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-mac.dmg) | [FaceMatchingTool-Pro-mac.dmg](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-Pro-mac.dmg) | Signed and notarized by Apple. Requires an M1 or later Mac. |
| Windows 10/11 (64-bit) | [FaceMatchingTool-windows-setup.exe](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-windows-setup.exe) ([.zip](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-windows.zip)) | [FaceMatchingTool-Pro-windows-setup.exe](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-Pro-windows-setup.exe) ([.zip](https://github.com/abdulrhmanmagdy1/face-matching-tool/releases/latest/download/FaceMatchingTool-Pro-windows.zip)) | If SmartScreen appears, click **More info → Run anyway**. The .zip is a portable version. |
| Web demo (Pro features) | [Open the web demo](https://face-matching-121313629955.us-central1.run.app) | | No install; works on phones. The first visit after a period of inactivity can take a few seconds to start. |

Download page: https://abdulrhmanmagdy1.github.io/face-matching-tool/

Installers include the face models, so the apps run fully offline with no download on first launch.
Both editions can be installed side by side.
Developers can also [run from source](#run-from-source).

## Features

| | Basic (`app_basic.py`) | Pro (`app_pro.py`) | Web |
|---|:-:|:-:|:-:|
| Select Face 1 and Face 2, side-by-side preview | ✓ | ✓ | ✓ |
| Face detection and 1:1 verification | ✓ | ✓ | ✓ |
| Match / No Match decision with similarity score | ✓ | ✓ | ✓ |
| Clear errors for invalid images and missing faces | ✓ | ✓ | ✓ |
| Confidence band (high confidence / inconclusive / low) | | ✓ | ✓ |
| Detected face box and landmarks drawn on the preview | | ✓ | ✓ |
| Image-quality warnings (size, blur, lighting, pose, several faces) | | ✓ | ✓ |
| PDF report of the comparison | | ✓ | ✓ |
| Camera capture | | ✓ | ✓ |

## How it works

```mermaid
flowchart LR
    A[Image] --> B[SCRFD<br/>face + 5 landmarks]
    B --> C[Align<br/>112×112]
    C --> D[ArcFace<br/>512-d embedding]
    D --> E[Cosine<br/>similarity]
    E --> F{≥ 0.30?}
    F -- yes --> G[Match]
    F -- no --> H[No Match]
```

Each image goes through face detection (SCRFD), alignment to a standard
template using five landmarks, and an ArcFace embedding. The two embeddings
are compared by cosine similarity. The models are pretrained and run with
ONNX Runtime on the CPU. No training is involved.

The engine also handles photos that often defeat face matchers: faces that
fill the whole frame (tight portrait crops), photos turned sideways, phone
photos in any EXIF orientation, heads tilted up to 60 degrees, very small and
very large images, colour casts and grayscale, sunglasses and partly covered
faces. Dark, blurry or very small inputs are flagged and reported as
inconclusive rather than silently trusted. A photo turned upside down without
EXIF orientation is not yet handled reliably.

**Threshold 0.30.** On the LFW benchmark (6,000 pairs) the engine reaches
99.80% accuracy; at 0.30 no false match occurred (0 of 3,000 different-person
pairs) and 0.50% of same-person pairs were rejected.

**Confidence band.** The Pro and web versions also show a band:
**high** (similarity ≥ 0.40), **inconclusive** (0.20–0.40) or **low**
(< 0.20). The band is for display only; the Match / No Match decision always
uses the 0.30 threshold. When either image is blurry, too dark or
overexposed, the band is shown as "inconclusive" instead of "high" or "low",
and a very small face also turns "low" into "inconclusive": a score from a
poor image deserves a manual check, so the app never shows a confident verdict
on an input it has flagged.

See [references/references.md](references/references.md) for the
calibration, the bands and the research behind each design choice.

## Error handling

| Situation | Result |
|---|---|
| File is not a readable or supported image | The affected face (1 or 2) is named, with the supported formats. |
| Image too small, or too large to process | The affected face is named with the size limit. |
| No face found | The affected face is named; the user is asked for a clearer, front-facing photo. |
| Several faces in one photo | The largest face is used; Pro and web show a warning. |
| Models missing or damaged | A message explains how to download them again or place them manually. |

## Privacy

The desktop app processes images locally and never sends them anywhere. The
web app processes each uploaded image for the duration of the request and does
not store it.

## Run from source

Requires Python 3.9 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

| App | Command (from the repository root) |
|---|---|
| Desktop, basic | `python desktop/app_basic.py` |
| Desktop, Pro | `python desktop/app_pro.py` |
| Web | `uvicorn web.server:app --port 8000`, then open http://localhost:8000 |

On Linux, Tk may need to be installed separately (for example
`sudo apt install python3-tk`).

On the first run the face models (about 290 MB, the InsightFace `buffalo_l`
pack) are downloaded once to `~/.face-matching-tool/models` and verified by
checksum. To use a local copy instead, set `FMT_MODELS_DIR` to a folder that
contains `det_10g.onnx` and `w600k_r50.onnx`.

### Docker (web app)

```bash
docker build -t face-matching-web .
docker run --rm -p 7860:7860 face-matching-web
```

Open http://localhost:7860. The models are downloaded at build time, so the
container runs without network access. See [web/README.md](web/README.md) for
the HTTP API.

### Tests

```bash
pip install pytest
pytest
```

Tests that need the models are skipped when the models cannot be obtained.
See [tests/README.md](tests/README.md).

### Threshold calibration

[`tools/calibrate_lfw.py`](tools/calibrate_lfw.py) reproduces the LFW figures
above. Download instructions for the dataset are in
[references/references.md](references/references.md#3-comparison-metric-and-decision-threshold).

```bash
python tools/calibrate_lfw.py <path to lfw> <path to pairs.txt>
```

## Project layout

```
core/         matching engine: detector, aligner, embedder, matcher, quality checks, PDF report
desktop/      app_basic.py (basic), app_pro.py (Pro), camera capture
web/          web app: FastAPI server and static page
packaging/    installer build configuration for macOS and Windows
tools/        LFW threshold calibration script
tests/        engine, desktop and web tests with sample images
references/   design rationale, calibration and bibliography
Dockerfile    container image for the web app
```

## License

The source code is released under the [MIT License](LICENSE).

The pretrained models come from the
[InsightFace model zoo](https://github.com/deepinsight/insightface) and are
licensed for **non-commercial research use only**. They are not part of this
repository and are not covered by the MIT License.
