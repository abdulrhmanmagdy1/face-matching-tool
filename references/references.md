# References & design notes

Each key design decision is documented here with a citation to the sources below.

## Core papers
- **FaceNet** — Schroff et al., 2015. Embeddings + triplet loss.
- **ArcFace** — Deng et al., 2019. Additive angular margin loss (our embedder).
- **RetinaFace** — Deng et al., 2020. Face detection + landmarks.
- **MTCNN** — Zhang et al., 2016. Joint detection + alignment.
- **NIST FRVT** — Face Recognition Vendor Test. Thresholds, FAR/FRR, forensic.

## Decisions (to justify with the above)
- Why ArcFace over FaceNet/VGG-Face.
- Cosine distance + threshold value and its FAR/FRR tradeoff.
- Detection + alignment choice.
- Image-quality gating.
