# Packaging-time pilot reproduction

The unchanged archived `train_pilot.py` was executed in an isolated copy. No solver rerun. Original artifacts remain in `models/gnn/pilot/`. These are newly reproduced outputs, not historical results; the same dataset is used. This is a smoke test, not independent validation.

Environment: Python 3.13.5, PyTorch 2.10.0+cpu, NumPy 2.3.5, scikit-learn 1.8.0, matplotlib 3.10.8.

Original final standardized training MSE: 0.04128852; rerun: 0.04052958.
