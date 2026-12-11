# Web app

A browser front end for the same face matching engine used by the desktop app.
It runs on desktop and mobile browsers: pick or photograph two faces, compare
them, and download the PDF report.

## Run locally

From the repository root, with the project dependencies installed
(`pip install -r requirements.txt`):

```bash
uvicorn web.server:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. The models are downloaded on first start if they
are not already cached.

Browsers only allow camera access on `https://` pages or `localhost`. When you
open the app from a phone over plain HTTP on your LAN, "Take photo" falls back
to the phone's camera app through the file picker.

## Run with Docker

The image installs only the server dependencies and downloads the models at
build time, so containers start without network access.

```bash
docker build -t face-matching-web .
docker run --rm -p 7860:7860 face-matching-web
```

Open http://localhost:7860. The same image runs on Hugging Face Spaces
(Docker SDK, `app_port: 7860`).

## API

| Method | Path          | Body                                        | Response                    |
|--------|---------------|---------------------------------------------|-----------------------------|
| POST   | `/api/compare` | multipart `face1`, `face2` (JPEG/PNG/WebP/BMP) | JSON result (below)         |
| POST   | `/api/report`  | same as `/api/compare`                       | `application/pdf`           |
| GET    | `/healthz`     | none                                        | `{"status": "ok"}` or 503   |

`/api/compare` returns:

```json
{
  "match": true,
  "similarity": 0.7983,
  "distance": 0.2017,
  "threshold": 0.3,
  "band": "high",
  "faces": [{"bbox": [x1, y1, x2, y2], "landmarks": [[x, y], ...], "det_score": 0.9}, ...],
  "quality": [{"face_size": 210, "sharpness": 140.2, "brightness": 120.5,
               "yaw_ratio": 0.04, "num_faces": 1, "warnings": []}, ...]
}
```

`band` is `high` (similarity ≥ 0.40), `inconclusive` (0.20–0.40) or `low`
(< 0.20). `high` is capped at `inconclusive` when either face is blurry, too
dark or overexposed. It is for display only; `match` uses the 0.30 threshold.

Errors return HTTP 422 (or 503 when the models are unavailable):

```json
{"code": "no_face", "message": "No face detected in Face 2.", "face": 2}
```

`code` is `invalid_image`, `no_face` or `model_missing`; `face` is 1 or 2,
or `null` for model errors. Each upload is limited to 10 MB and 50 megapixels;
a request body over 21 MB is rejected with HTTP 413 before it is read.

Images are not kept: temporary files are deleted after each request.
