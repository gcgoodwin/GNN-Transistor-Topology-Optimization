# Results

- `expansion_family_summary.csv`: parsed family summaries from the 124-candidate expansion console output.
- `graph_distances_regenerated.csv`: **new packaging-time diagnostic**, computed using BFS on the regenerated 40 exact-match CDL graphs and 124 provisional reconstructed inputs. Includes all gate and diffusion nets (including supply rails), excludes bulk, and uses an undirected simple graph. Distances are structural, not physical routing length. The expanded graphs have not been matched to the original manifest. No claims about the full 192 are made.
- Original pilot metrics, model checkpoint and training curve are in `../models/gnn/pilot/`. The training-only loss curve is not a validation accuracy curve. The original exploratory leave-one-family-out evaluation covers three families only.
- `pilot_reproduction/`: separate packaging-time rerun of the unchanged pilot script. Original outputs remain untouched. See its README for environment and loss comparison.

Reproduce the graph-distance table with `python scripts/graph_distances.py > runs/graph_distances.csv` (create `runs/` first).
