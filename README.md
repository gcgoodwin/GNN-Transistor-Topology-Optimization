# GNN-Guided Multi-Objective Transistor Topology Optimization

**Goodwin Chen · Research in progress**

Can graph-based learning screen functionally equivalent transistor topologies before expensive placement and routing, while retaining valuable circuit-design trade-offs?

The goal is to predict physical and electrical design characteristics (area, routability, delay and power) from transistor-net connectivity. Promising candidates would be passed to a constraint-based physical-design solver. A graph transformer is a proposed comparison or extension, not a completed model.
![alt text](image.png)

![AOI221 layout visualization](visualizations/AOI221_2_5D_KLayout.png)

## Current evidence

| Experiment | Status |
|---|---|
| Topology generation | Original and expanded Python implementations included; ideal-switch equivalence checks |
| Archived physical evaluations | 56 candidate-level solver records across 5 families; 56 feasible, none proven infeasible |
| Expansion | 124 candidate-level console records across 12 additional families; 121 feasible, 3 unknown; final full manifest pending |
| BFS state-space experiment | Historical reported result: 52 → 60 → 68 fixed-pin candidates across six families; same 13 symmetry classes; no improved observed frontier. Original BFS code and final manifest pending. |
| Latest reported combined dataset | 192 candidates, 18 families, 189 solver-feasible, 3 unknown; **not fully bundled as a verified training dataset** |
| Preliminary GNN | Runnable 40-graph width/routing-cost regression pilot, including archived results and checkpoint |
| Width-constrained feasibility, delay and power | Planned; no completed labels in this bundle |

The pilot is a preliminary experiment, not proof of generalized prediction accuracy or end-to-end speedup. No claim of fabricated silicon, independent DRC/LVS, or measured electrical performance is made.

## Repository map

- `topology_generation/`: versioned generator/evaluator packages (`topcell`, `topcell_expand`). Evaluator remains alongside its original relative imports.
- `physical_evaluation/`: external solver setup and label definitions.
- `datasets/`: original manifests, extracted console labels, regenerated CDL inputs, provenance and archive.
- `models/gnn/pilot/`: preserved executable pilot and its original artifacts.
- `models/graph_transformer/`: planned extension, no fabricated implementation or results.
- `experiments/`: original AOI21 starter, expansion log, BFS record and future protocol.
- `results/`: family summaries, pilot metrics (in pilot folder), and new graph-distance diagnostics.
- `visualizations/`: original screenshots, no invented layouts.
- `docs/`: original proposal, notebook roadmap, notebook photos, methods and release checklist.
- `scripts/`: optional dataset inventory and verification utilities.

## Quick start

Python 3.10+ is recommended. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
PYTHONPATH=topology_generation python -m unittest topcell.test_topcell.TopologyTests.test_follow_up_orders_add_only_new_fixed_pin_graphs
python scripts/check_datasets.py
```

To reproduce the original pilot without overwriting archived outputs:

```sh
mkdir -p runs
cp -R models/gnn/pilot runs/pilot_reproduction
cd runs/pilot_reproduction
python train_pilot.py
```

Physical optimization requires the separate CPCellUCSD checkout, appropriate technology configuration and running Docker container. See [physical evaluation](physical_evaluation/README.md). The provided manifests reference historical solver outputs which are not all bundled.

## Related work and attribution

The topology-generation approach is inspired by TOPCELL, not presented as an independent invention of its published algorithm. Physical evaluation uses the separate CPCellUCSD project; earlier work explored SO3-Cell/Gurobi. See the [original proposal](docs/research_proposal_original.pdf) for research context and its bibliography and [third-party notes](docs/THIRD_PARTY.md) for release requirements. The original proposal describes intended research, not completed results.

**Private working snapshot:** review third-party terms, source attribution, notebook photos, screenshots, and data rights before publishing. No license has been assigned by this packaging step. See [release checklist](docs/RELEASE_CHECKLIST.md).
