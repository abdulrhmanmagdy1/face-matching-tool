# Face Matching Tool

A desktop application that compares two face photos and decides whether they
show the same person: **Match** or **No Match**. Once the face models are in
place, everything runs offline on your machine.

<!-- verify: screenshot path once captured -->
![Face Matching Tool comparing two photos](docs/screenshots/app.png)

## Download

<!-- verify: release assets, signing/notarization, web URL -->
| Platform | Get it | Notes |
|---|---|---|
| macOS | [`.dmg` from the latest release](../../releases/latest) | Signed and notarized by Apple. |
| Windows | [`.exe` from the latest release](../../releases/latest) | If SmartScreen appears, click **More info → Run anyway**. |
| Web | [Open the web app](https://huggingface.co/spaces/Abdulrhmanmagdy13/face-matching-tool) | No install; works on phones. |

Installers include the face models, so no download is needed on first launch.
Developers can also [run from source](#run-from-source).

## Features

| | Basic (`app_basic.py`) | Pro (`app_pro.py`) |
|---|:-:|:-:|
| Select Face 1 and Face 2, side-by-side preview | ✓ | ✓ |
| Face detection and 1:1 verification | ✓ | ✓ |
| Match / No Match decision with similarity score | ✓ | ✓ |
| Clear errors for invalid images and missing faces | ✓ | ✓ |
| Confidence band (high-confidence match / inconclusive / no match) | | ✓ |
| Detected face box and landmarks drawn on the preview | | ✓ |
| Image-quality warnings (size, blur, lighting, pose, several faces) | | ✓ |
| PDF report of the comparison | | ✓ |
| Webcam capture | | ✓ |

<!-- verify: Pro column against app_pro.py when it lands -->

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

**Threshold 0.30.** On the LFW benchmark (6,000 pairs) the engine reaches
99.80% accuracy; at 0.30 no false match occurred (0 of 2,994 different-person
pairs) and 0.50% of same-person pairs were rejected.
See [references/references.md](references/references.md) for the
calibration, the confidence bands and the research behind each design choice.

## Error handling

| Situation | What the user sees |
|---|---|
| File is not a readable image | "Face 1: the selected file is not a valid image." |
| No face found | "Face 2: no face was detected. Use a clearer, front-facing photo." |
| Several faces in one photo | The largest face is used; the Pro version shows a warning. <!-- verify: Pro --> |
| Models missing and no internet (source runs only) | A message explaining how to place the model files manually. |

## Privacy

The desktop app processes images locally and never sends them anywhere.
<!-- verify: web behavior -->
The web app processes uploaded images in memory and does not store them.

## Run from source

Requires Python 3.9 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python desktop/app_basic.py        # basic version
python desktop/app_pro.py          # Pro version
```

On Linux, Tk may need to be installed separately (for example
`sudo apt install python3-tk`).

On the first run the face models (about 290 MB, the InsightFace `buffalo_l`
pack) are downloaded once to `~/.face-matching-tool/models` and verified by
checksum. To use a local copy instead, set `FMT_MODELS_DIR` to a folder that
contains `det_10g.onnx` and `w600k_r50.onnx`.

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
core/         matching engine: detector, aligner, embedder, matcher, quality checks
desktop/      app_basic.py (basic) and app_pro.py (Pro)
web/          web app (FastAPI + static page) using the same engine
packaging/    installer build configuration for macOS and Windows
tools/        LFW threshold calibration script
tests/        engine tests and sample images
references/   design rationale, calibration and bibliography
```

## License

The source code is released under the [MIT License](LICENSE).

The pretrained models come from the
[InsightFace model zoo](https://github.com/deepinsight/insightface) and are
licensed for **non-commercial research use only**. They are not part of this
repository and are not covered by the MIT License.
