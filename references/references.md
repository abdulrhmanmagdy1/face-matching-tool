# References and Design Rationale

This document records the main design decisions of the matching engine and the
published work behind each one. Numbered citations refer to the
[bibliography](#bibliography) at the end.

## Pipeline overview

```
image -> SCRFD face detection + 5 landmarks -> similarity-transform alignment (112x112)
      -> ArcFace embedding (512-d, L2-normalized) -> cosine similarity -> threshold -> Match / No Match
```

Both models are pretrained and used for inference only, through ONNX Runtime.
No training is performed.

## 1. Face embedding: ArcFace

**Decision.** Faces are represented by 512-dimensional embeddings from an
ArcFace-trained ResNet-50 (`w600k_r50.onnx`, trained on WebFace600K, a subset
of WebFace260M [7]).

**Rationale.**
- FaceNet [1] established the approach of mapping faces to a compact embedding
  space where distance corresponds to identity, trained with a triplet loss.
  Triplet training depends on careful triplet mining and converges slowly.
- ArcFace [2] adds an additive angular margin to the softmax loss, directly
  enforcing a geodesic margin between identities on the hypersphere. It
  outperforms triplet-loss and earlier margin-based losses on LFW, CFP-FP,
  AgeDB, MegaFace and IJB-B/C [2].
- Because ArcFace is trained on angles, cosine similarity between
  L2-normalized embeddings is the natural comparison metric (Section 3).

## 2. Face detection and alignment: SCRFD + 5-point similarity transform

**Decision.** Faces are detected with SCRFD (`det_10g.onnx`) [4], which also
predicts five landmarks (eyes, nose tip, mouth corners). Each face is aligned
to the canonical 112x112 ArcFace template with a similarity transform
(rotation, uniform scale, translation) estimated from the five landmark
pairs [9]. When several faces are
present, the largest one is used, and this is reported to the user.

**Rationale.**
- MTCNN [5] showed that jointly predicting face boxes and five landmarks, then
  aligning, improves recognition. Its three-stage cascade is slower than
  modern single-shot detectors.
- RetinaFace [3] is a single-shot, multi-level detector with landmark
  regression that set the state of the art on WIDER FACE.
- SCRFD [4] keeps the RetinaFace-style output (box + 5 landmarks) but
  redistributes training samples and computation across scales. This gives
  higher WIDER FACE accuracy at a fraction of the cost, which suits CPU-only
  desktop inference.
- The embedder was trained on faces aligned to the same 5-point template, so
  using the same alignment at inference time is required for the stated
  accuracy. A similarity transform preserves face shape (no shear), unlike a
  full affine warp.

**Two robustness steps** were added after testing on real photos:
- *Tightly cropped faces.* SCRFD misses a face that fills about 70% or more of
  the image width, a common portrait crop. When the first pass finds no face,
  the image is padded with a black border of half its size and searched again;
  coordinates are mapped back. On LFW this also recovers the 17 pairs where no
  face had been found, without changing any reported figure.
- *Sideways faces.* Photos rotated without EXIF orientation (scans,
  screenshots, edited images) leave the detector working but cut the ArcFace
  score sharply. The direction from the eyes to the mouth gives the face's
  orientation; beyond 45 degrees the image is turned upright by 90, 180 or 270
  degrees and detected again. On LFW turned 90 degrees, same-person matches
  rose from 74% to 95% (270 degrees: 72% to 96%), with no false match. Faces
  tilted up to 45 degrees are handled by the alignment.
- *Known limit: upside-down photos.* On a face turned 180 degrees SCRFD often
  returns landmarks that look upright, so the turn is not detected; 41 of 100
  such LFW pairs match. No false match occurs, but these pairs are rejected.

## 3. Comparison metric and decision threshold

**Decision.** The score is the cosine of the two L2-normalized embeddings.
The reported similarity is the cosine clamped to [0, 1]; the reported
distance is 1 - cosine (unclamped). The decision is
**Match if similarity >= 0.30**.

**Rationale.** A verification threshold trades false matches (FMR / FAR)
against false non-matches (FNMR / FRR) [12]. NIST evaluates 1:1 algorithms at
fixed low false-match rates rather than at peak accuracy [6], because accepting
the wrong person is usually the costlier error. We therefore place the
threshold above the observed impostor distribution, not at the
accuracy-optimal point.

**Calibration.** The engine's own detector, aligner and embedder were run on
the LFW [8] standard verification protocol: 6,000 pairs (3,000 genuine, 3,000
impostor) in 10 folds. A face was found in every image, so no pair was
skipped. (Before the detector retried tightly cropped faces on a padded image,
17 pairs, 11 genuine and 6 impostor, had to be skipped; the figures below
did not otherwise change.)

| | Value |
|---|---|
| Impostor similarity: mean / 99.9th percentile / max | 0.004 / 0.218 / 0.246 |
| Genuine similarity: mean / 1st percentile | 0.672 / 0.387 |
| 10-fold accuracy (accuracy-optimal threshold ≈ 0.23) | 99.80% ± 0.18 |
| At threshold 0.30: FAR | 0.00% (0 / 3,000 impostor pairs) |
| At threshold 0.30: FRR | 0.50% |

LFW images are centered crops that often contain other people, so the
calibration selects the face nearest the image center, as is conventional for
LFW. The application instead uses the largest face, since the user supplies a
photo of the subject. FRR at 0.30 is 0.50% with center selection and
1.23% with largest-face selection (10-fold accuracy 99.45%); the difference comes from a
bystander being selected, not from the threshold. FAR is 0% under both rules.

Raising the threshold from the accuracy-optimal ≈ 0.23 to 0.30 costs about
0.2 percentage points of FRR and leaves a margin of more than 0.05 above the
highest impostor score. With 3,000 impostor pairs and no false match, the 95%
upper bound on FAR is about 0.1% (rule of three). LFW is an easy, mostly
frontal benchmark, so error rates on difficult real-world images will be
higher. This is why the quality checks in Section 4 are reported next to the
decision.

**Confidence bands.** The Pro version of the application reports the score in
three bands. The binary decision is unchanged at 0.30.

| Similarity | Band | LFW evidence |
|---|---|---|
| >= 0.40 | Match (high confidence) | no impostor pair; 98.9% of genuine pairs |
| 0.20 – 0.40 | Inconclusive (manual review advised) | 0.8% of genuine, 0.1% of impostor pairs |
| < 0.20 | No match | 99.9% of impostor pairs |

When either face is blurry, too dark or overexposed (Section 4), both the high
and the low band are shown as inconclusive, and a face smaller than 50 px also
turns low into inconclusive, since those checks mean the score may be
unreliable in either direction.

**Reproducing.** Download `lfw.tgz` and `pairs.txt` from the LFW site
(http://vis-www.cs.umass.edu/lfw/; mirrored at
https://ndownloader.figshare.com/files/5976018 and
https://ndownloader.figshare.com/files/5976006), extract the archive, then run:

```
python tools/calibrate_lfw.py <path to lfw> <path to pairs.txt>            # center face
python tools/calibrate_lfw.py <path to lfw> <path to pairs.txt> --largest  # application rule
```

The dataset is not part of this repository.

## 4. Image quality gating

**Decision.** Each image must contain a face found at the detector's 0.5
score threshold; otherwise the comparison stops with an error. The selected
face is then checked for: face size in pixels, sharpness (variance of the
Laplacian [10] on the aligned crop), brightness, approximate head yaw
(frontality, from the nose offset relative to the eyes), and whether several
faces were found. Failing checks do not change the decision. They raise a
reliability warning next to it.

**Rationale.**
- Recognition error rates rise sharply for low-resolution, blurred, poorly lit
  or strongly non-frontal faces. NIST evaluations report the quality of the
  input images as a dominant factor in false non-match rates [6].
- ISO/IEC 29794-5 [11] defines face image quality components (sharpness,
  illumination, pose, resolution) along the same lines. The checks here are a
  lightweight subset of those components.
- The variance of the Laplacian is a standard, fast focus measure [10].
- Surfacing quality next to the score, rather than hiding it, lets the user
  judge how much weight to give a result.

## Model license

The pretrained models are from the InsightFace model zoo (`buffalo_l` pack:
`det_10g.onnx` for detection, `w600k_r50.onnx` for recognition). InsightFace
states that these pretrained models and their training data are available
**for non-commercial research purposes only**. The source code of this project
is licensed separately (see `LICENSE`). The model weights are not part of this
repository; they are downloaded from the InsightFace release on first run or
bundled with the installers under the same terms. Commercial use requires a
license from the model authors.

## Bibliography

1. F. Schroff, D. Kalenichenko, J. Philbin. *FaceNet: A Unified Embedding for
   Face Recognition and Clustering.* CVPR 2015. arXiv:1503.03832.
2. J. Deng, J. Guo, N. Xue, S. Zafeiriou. *ArcFace: Additive Angular Margin
   Loss for Deep Face Recognition.* CVPR 2019. arXiv:1801.07698.
3. J. Deng, J. Guo, E. Ververas, I. Kotsia, S. Zafeiriou. *RetinaFace:
   Single-Shot Multi-Level Face Localisation in the Wild.* CVPR 2020.
   doi:10.1109/CVPR42600.2020.00525. arXiv:1905.00641.
4. J. Guo, J. Deng, A. Lattas, S. Zafeiriou. *Sample and Computation
   Redistribution for Efficient Face Detection.* arXiv:2105.04714, 2021
   (ICLR 2022).
5. K. Zhang, Z. Zhang, Z. Li, Y. Qiao. *Joint Face Detection and Alignment
   Using Multitask Cascaded Convolutional Networks.* IEEE Signal Processing
   Letters 23(10), 2016. arXiv:1604.02878.
6. P. Grother, M. Ngan, K. Hanaoka. *Face Recognition Vendor Test (FRVT)
   Part 1: Verification* (ongoing; now NIST FRTE 1:1). National Institute of
   Standards and Technology. https://pages.nist.gov/frvt/
7. Z. Zhu et al. *WebFace260M: A Benchmark Unveiling the Power of
   Million-Scale Deep Face Recognition.* CVPR 2021. arXiv:2103.04098.
8. G. B. Huang, M. Ramesh, T. Berg, E. Learned-Miller. *Labeled Faces in the
   Wild: A Database for Studying Face Recognition in Unconstrained
   Environments.* University of Massachusetts, Amherst, Technical Report
   07-49, 2007.
9. S. Umeyama. *Least-Squares Estimation of Transformation Parameters Between
   Two Point Patterns.* IEEE TPAMI 13(4), 1991.
10. J. L. Pech-Pacheco, G. Cristóbal, J. Chamorro-Martínez,
    J. Fernández-Valdivia. *Diatom Autofocusing in Brightfield Microscopy: a
    Comparative Study.* ICPR 2000.
11. ISO/IEC 29794-5:2025. *Information technology — Biometric sample quality —
    Part 5: Face image data.*
12. ISO/IEC 19795-1:2021. *Information technology — Biometric performance testing
    and reporting — Part 1: Principles and framework.* (Definitions of FMR /
    FNMR.)
13. InsightFace: 2D and 3D Face Analysis Project — model zoo and license.
    https://github.com/deepinsight/insightface
