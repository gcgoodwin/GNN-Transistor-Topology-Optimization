# GNN research notebook roadmap — December 8, 2026

Purpose: document the progression from verified transistor topologies and physical labels to a defensible preliminary GNN and held-out evaluation. Preserve original experiments and distinguish plans from completed work.

| Entry | Subject | Deliverable |
|---|---|---|
| 1 | Routability and physical constraints | TOPCELL comparison; test width-constrained feasibility and retain unrestricted labels. |
| 2 | Dataset construction and summary | Expand function diversity; record generated, verified and evaluated counts, graph sizes, symmetry classes, feasibility classes (including unknown), area and routing-cost distributions; delay/power missing until characterized. |
| 3 | GNN architecture planning | Calculate graph distance/diameter statistics; define transistor/net features, typed message passing, pooling and separate heads; compute actual trainable parameter counts. |
| 4 | Architecture selection | Compare depth/width configurations (3×16, 2×32, 3×32, 4×32, 3×64 as starting candidates) on identical function-grouped validation splits, budgets and seeds; choose using validation metrics, not test data. |
| 5 | Loss and optimization | Use two raw logits with cross-entropy for binary feasibility if both classes exist, or compare hinge loss separately; softmax for inference. Standardize regression targets using training statistics; MSE or Huber with masks for missing labels. Compare Adam with fixed learning rate to a validation-driven reduction schedule (initial 0.002, reduction factor 0.5 as provisional starting values). Explain step size rather than changing the loss slope. |
| 6 | Training results | Train selected architecture; log actual train/validation losses, learning rate, classification accuracy and balanced metrics when supported, regression MAE/RMSE/R², predicted-vs-measured plots, confusion matrix and test results. Compare simple baselines; report Pareto-frontier retention later when supported. |

## Protocol
- Current reported dataset: 68 fixed-pin topologies, 6 cell families, 13 input-symmetry classes, 68 solver-feasible and 0 proven infeasible under existing settings. New labels pending. Previous GNN pilot used 40 graphs across 3 families; this roadmap is for a more systematic experiment.
- Proposed width-cap pilot: AOI211 and OAI211 5 CPP; AOI221 6 CPP. Verify implementation and existing width constraints first; caps are not TOPCELL's disclosed settings. Record R(G,w) separately with width as a model input if multiple budgets are used. Feasible=1, proven infeasible=0, unknown=missing; no fake labels. Preserve original outcomes.
- Use function-grouped splits (including equivalent pin-renamed functions where applicable); ensure sufficient independent groups and both classes for classification metrics. If insufficient, report exploratory results and defer claims.
- Source: Song et al., TOPCELL (2026), §§4.3.3–4.4, https://arxiv.org/html/2604.14237v1. Reports 7,918 unique netlists, 254 nonconstant three-input functions, 2,039 designs labeled unroutable by NVCell 2 at 2 nm. The dataset-method section does not disclose a maximum width or area cap.
