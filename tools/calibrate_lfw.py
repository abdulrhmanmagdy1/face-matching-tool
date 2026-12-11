"""Measure the match threshold on the LFW verification protocol (6,000 pairs, 10 folds).

Usage: python tools/calibrate_lfw.py <lfw dir> <pairs.txt> [--largest]
--largest selects the largest face (the application's rule) instead of the one nearest the center.
Data (not part of this repository): lfw.tgz and pairs.txt, see references/references.md.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.aligner import align  # noqa: E402
from core.detector import Detector  # noqa: E402
from core.embedder import Embedder  # noqa: E402
from core.matcher import THRESHOLD, load_image  # noqa: E402
from core.models import ensure_models  # noqa: E402


def center_face(faces, shape):
    # LFW crops are centered on the subject; other faces in the frame are bystanders.
    h, w = shape[:2]
    return min(faces, key=lambda f: (f["bbox"][0] + f["bbox"][2] - w) ** 2 + (f["bbox"][1] + f["bbox"][3] - h) ** 2)


def read_pairs(lfw, pairs_txt):
    path = lambda name, n: Path(lfw) / name / f"{name}_{int(n):04d}.jpg"  # noqa: E731
    for line in Path(pairs_txt).read_text().splitlines()[1:]:
        t = line.split("\t")
        if len(t) == 3:
            yield path(t[0], t[1]), path(t[0], t[2]), True
        elif len(t) == 4:
            yield path(t[0], t[1]), path(t[2], t[3]), False


def main(lfw, pairs_txt, largest=False):
    models = ensure_models()
    detector, embedder = Detector(models / "det_10g.onnx"), Embedder(models / "w600k_r50.onnx")
    cache = {}

    def embed(p):
        if p not in cache:
            img = load_image(p, 1)
            faces = detector.detect(img)
            aligned = align(img, (faces[0] if largest else center_face(faces, img.shape))["landmarks"]) if faces else None
            cache[p] = None if aligned is None else embedder.embed(aligned)
        return cache[p]

    rows, skipped = [], {True: 0, False: 0}
    for k, (a, b, same) in enumerate(read_pairs(lfw, pairs_txt)):
        ea, eb = embed(a), embed(b)
        if ea is None or eb is None:
            skipped[same] += 1
            continue
        rows.append((float(ea @ eb), same, k // 600))  # pairs.txt: 10 consecutive folds of 600
    s, y, fold = (np.array(c) for c in zip(*rows))
    gen, imp = s[y], s[~y]

    grid = np.arange(0.0, 1.0, 0.005)
    accs, best = [], []
    for f in range(10):
        tr, te = fold != f, fold == f
        t = grid[np.argmax([((s[tr] >= t) == y[tr]).mean() for t in grid])]
        best.append(t)
        accs.append(((s[te] >= t) == y[te]).mean())

    print(f"pairs: {len(s)} (skipped, no face: {skipped[True]} genuine, {skipped[False]} impostor)")
    print(f"impostor: mean {imp.mean():.3f}  p99.9 {np.percentile(imp, 99.9):.3f}  max {imp.max():.3f}")
    print(f"genuine:  mean {gen.mean():.3f}  p1 {np.percentile(gen, 1):.3f}")
    print(f"10-fold accuracy: {np.mean(accs) * 100:.2f}% +- {np.std(accs) * 100:.2f} (best threshold ~{np.mean(best):.3f})")
    for t in sorted({0.20, THRESHOLD, 0.40}):
        print(f"t={t:.2f}  FAR {(imp >= t).mean() * 100:.2f}%  FRR {(gen < t).mean() * 100:.2f}%")
    print(f"bands: >=0.40 genuine {(gen >= 0.4).mean() * 100:.1f}% impostor {(imp >= 0.4).mean() * 100:.1f}% | "
          f"0.20-0.40 genuine {((gen >= 0.2) & (gen < 0.4)).mean() * 100:.1f}% impostor {((imp >= 0.2) & (imp < 0.4)).mean() * 100:.1f}% | "
          f"<0.20 impostor {(imp < 0.2).mean() * 100:.1f}%")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--largest"]
    if len(args) != 2:
        sys.exit(__doc__)
    main(*args, largest="--largest" in sys.argv)
