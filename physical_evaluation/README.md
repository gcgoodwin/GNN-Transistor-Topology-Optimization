# Physical evaluation

The original evaluator is in `../topology_generation/topcell/evaluate.py`; the expansion version is in `../topology_generation/topcell_expand/evaluate.py`. Both require a separate [CPCellUCSD checkout](https://github.com/ABKGroup/CPCellUCSD) and a compatible technology layer/config. The archived solver checkout commit is `8a5050e726ca9160bb5fb11c1214852f5c78cc4d`; do not assume a different version gives identical outputs. Docker must mount the checkout at `/work`. No upstream solver or PDK has been copied into this repo.

From the repository root, with the existing checkout and container already configured (replace paths if needed):

```sh
export PYTHONPATH="$PWD/topology_generation"
CP="$HOME/CPCellUCSD"
CONFIG="$CP/output/PROBE3_FinFET_2F_4T_4530OF0/SH/config/AOI21_C00.json"
python -m topcell_expand.evaluate prepare --cpcell "$CP" --output "$PWD/runs/expanded_prepare"
python -m topcell_expand.evaluate solve --cpcell "$CP" --container cpcell --config "$CONFIG" --budget 20 --output "$PWD/runs/expanded_solve"
```

Use fresh output paths. The evaluator stores hashes and process statuses. Verify the Docker bind mount and config before execution. These external solver commands have not been rerun in this packaging environment.

## Label definitions

- Feasible = solver exports a usable solution under encoded constraints. Infeasible = solver proves infeasibility under those constraints. UNKNOWN/timeouts/errors are missing labels, never negatives.
- `width_cpp` is the exported `COL` field, not raw `cpp` objective. At the observed 45 nm pitch and fixed 144 nm height, modeled area = CPP × 45 × 144 / 1e6 square micrometers.
- Weighted routing cost is active routing edges plus 5 × active via edges in the solver routing graph; it is not physical wirelength in nanometers.
- A feasible but nonoptimal result is an incumbent, not a certified global minimum. Solver-optimal refers to the encoded weighted objective.
- Independent DRC/LVS, delay and power are not established by the archived records.

Width caps (AOI211/OAI211 5 CPP; AOI221 6 CPP) are hypotheses to test, not existing labels. Record width budget as an input when training across budgets, and keep original unconstrained-by-additional-cap outcomes separately.
