# codec_leak (outside the libisyntax repo)
Experiment: can a model detect, or exploit, the codec fingerprint (Philips Q2, JPEG, JPEG 2000)?
Plan and literature: libisyntax/docs/Compression_and_ML_Literature_Claude.md
Environment (created 2026-12-10, WSL, RTX A2000 12 GB): `venv/` (Python 3.14.4, torch 2.15.0+cu132, torchvision 0.29.2, transformers 5.27.0, scikit-learn 1.10.0).
Run scripts with `HF_HOME=$PWD/models ./venv/bin/python -I script.py` (weights cached in `models/`, then fully offline).
Model: facebook/dinov2-base (open, no login).
