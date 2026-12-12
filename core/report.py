"""One-page PDF comparison report (reportlab)."""

import hashlib
import io
from datetime import datetime
from pathlib import Path

import cv2
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from . import __version__
from .aligner import align
from .matcher import confidence_band, load_image

BLUE = HexColor("#0165B4")
TEXT = HexColor("#1A1F26")
MUTED = HexColor("#5B6573")
BORDER = HexColor("#D9DEE5")
GREEN, AMBER, RED = HexColor("#1E8E3E"), HexColor("#B26A00"), HexColor("#C62828")
BANDS = {
    "high": ("High confidence", GREEN),
    "inconclusive": ("Inconclusive — manual review recommended", AMBER),
    "low": ("Low similarity", RED),
}
MAX_EMBED_PX = 1000  # ~300 dpi for the 232 pt image box
MODELS = "Detector: SCRFD (det_10g)  ·  Recognizer: ArcFace ResNet-50 (w600k_r50)"


def build_report(result, image1, image2, out_path, labels=None, hashes=None):
    """Write a one-page A4 PDF for a FaceMatcher.compare() result; return out_path.

    The SHA-256 of each input is computed when the report is built.
    labels: optional (label1, label2) naming the inputs, e.g. original upload
    names; by default a path shows its file name and an array is a camera snapshot.
    hashes: optional ((kind, sha256 hex), ...) to show instead, e.g. of the uploaded bytes.
    """
    images = [load_image(img, i) for i, img in enumerate((image1, image2), start=1)]
    hashes = hashes or [_sha256(src) for src in (image1, image2)]
    now = datetime.now().astimezone()
    labels = labels or [
        f"File: {Path(src).name}" if isinstance(src, (str, Path)) else f"Camera snapshot {now:%H:%M:%S}"
        for src in (image1, image2)
    ]
    W, H = A4
    m = 40
    c = canvas.Canvas(str(out_path), pagesize=A4)
    c.setTitle("Face Comparison Report")

    # Header
    c.setFillColor(BLUE)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(m, H - 50, "Face Comparison Report")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9)
    c.drawRightString(W - m, H - 50, now.strftime("%Y-%m-%d %H:%M:%S UTC%z"))
    _rule(c, m, H - 62, W - m)

    # Images with detections, and aligned crops
    col = (W - 2 * m - 20) / 2
    for i, (img, face, q) in enumerate(zip(images, result["faces"], result["quality"])):
        x = m + i * (col + 20)
        c.setFillColor(TEXT)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x, H - 80, f"Image {i + 1}")
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8)
        c.drawString(x, H - 93, _fit(_latin(labels[i]), col))
        _image(c, _annotate(img, face), x, H - 332, col, 232)
        crop = align(img, face["landmarks"])
        if crop is not None:
            _image(c, crop, x, H - 422, 80, 80)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8)
        c.drawString(x + 88, H - 352, "Aligned face (112 × 112)")
        c.drawString(x + 88, H - 366, f"Detection score {face['det_score']:.2f}")
        c.drawString(x + 88, H - 380, f"Face size {q['face_size']} px · sharpness {q['sharpness']:.0f}")
        c.drawString(x + 88, H - 394, f"Brightness {q['brightness']:.0f} · yaw ratio {q['yaw_ratio']:.2f}")
        warnings = q["warnings"] or ["No quality issues detected."]
        c.setFillColor(AMBER if q["warnings"] else GREEN)
        for k, w in enumerate(warnings):
            c.drawString(x, H - 440 - 12 * k, f"• {w[0].upper()}{w[1:]}")
    _rule(c, m, H - 495, W - m)

    # Decision
    label, color = BANDS[confidence_band(result["similarity"], result["quality"])]
    c.setFillColor(GREEN if result["match"] else RED)
    c.setFont("Helvetica-Bold", 30)
    c.drawString(m, H - 540, "MATCH" if result["match"] else "NO MATCH")
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(m, H - 562, label)
    rows = [
        ("Similarity", f"{result['similarity']:.1%}"),
        ("Cosine similarity", f"{1 - result['distance']:.4f}"),
        ("Cosine distance", f"{result['distance']:.4f}"),
        ("Match threshold", f"{result['threshold']:.0%}"),
    ]
    for k, (name, value) in enumerate(rows):
        y = H - 520 - 16 * k
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 10)
        c.drawString(W / 2 + 20, y, name)
        c.setFillColor(TEXT)
        c.setFont("Courier-Bold", 10)
        c.drawRightString(W - m, y, value)
    _rule(c, m, H - 590, W - m)

    # Traceability
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(m, H - 612, "Traceability")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(m, H - 628, MODELS)
    for i, (kind, digest) in enumerate(hashes):
        c.drawString(m, H - 644 - 12 * i, f"Image {i + 1} SHA-256 ({kind}):")
        c.setFont("Courier", 8)
        c.drawString(m + 150, H - 644 - 12 * i, digest)
        c.setFont("Helvetica", 8)
    c.drawString(m, 40, f"Face Matching Tool v{__version__}  ·  Automated 1:1 face comparison. The result supports, and does not replace, expert review.")
    c.showPage()
    c.save()
    return out_path


def _latin(label):
    """Hide a name the built-in PDF fonts can't draw (they cover cp1252 only)."""
    # shortcut: non-Latin names are hidden, not shown; upgrade with a Unicode TTF + Arabic shaping/RTL.
    try:
        label.encode("cp1252")
        return label
    except UnicodeEncodeError:
        prefix, _, name = label.rpartition(": ")
        ext = Path(name).suffix
        return f"{prefix or 'File'}: (name not shown){ext if ext.isascii() else ''}"


def _sha256(src):
    if isinstance(src, (str, Path)):
        return "file", hashlib.sha256(Path(src).read_bytes()).hexdigest()
    return "pixel data", hashlib.sha256(src.tobytes()).hexdigest()


def _annotate(img, face):
    out = img.copy()
    t = max(2, round(max(img.shape[:2]) / 300))
    x1, y1, x2, y2 = map(round, face["bbox"])
    cv2.rectangle(out, (x1, y1), (x2, y2), (180, 101, 1), t)  # brand blue, BGR
    for x, y in face["landmarks"]:
        cv2.circle(out, (round(x), round(y)), t + 2, (255, 255, 255), -1)
        cv2.circle(out, (round(x), round(y)), t + 2, (180, 101, 1), max(1, t // 2))
    return out


def _image(c, bgr, x, y, w, h):
    """Draw a BGR image fitted (aspect kept) and centred in the box, with a thin border."""
    ih, iw = bgr.shape[:2]
    if max(ih, iw) > MAX_EMBED_PX:  # keeps the PDF small for large photos
        f = MAX_EMBED_PX / max(ih, iw)
        bgr = cv2.resize(bgr, (round(iw * f), round(ih * f)), interpolation=cv2.INTER_AREA)
    _, png = cv2.imencode(".png", bgr)
    s = min(w / iw, h / ih)
    c.drawImage(ImageReader(io.BytesIO(png.tobytes())), x + (w - iw * s) / 2, y + (h - ih * s) / 2, iw * s, ih * s)
    c.setStrokeColor(BORDER)
    c.rect(x, y, w, h, stroke=1, fill=0)


def _fit(text, width, font="Helvetica", size=8):
    """Shorten text with an ellipsis so it fits width."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text + "…"


def _rule(c, x1, y, x2):
    c.setStrokeColor(BORDER)
    c.line(x1, y, x2, y)
