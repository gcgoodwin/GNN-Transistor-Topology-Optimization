# Packaging validation

- Six available historical unit tests passed. The seventh test requires the missing CPCellUCSD CDL library and was not run.
- The archived 56-row and console-derived 124-row label tables passed count and status checks.
- Regenerated 40 candidate CDL files match archived SHA-256 digests and canonical IDs. All 164 regenerated candidates passed the existing ideal-switch truth-table verification. Expansion identity-to-label joins remain unverified.
- The graph-distance diagnostic reproduced exactly using its included script.
- The original GNN pilot executed successfully on a separate copy; new output is under `results/pilot_reproduction/`. The archived result/checkpoint were not overwritten.
- No physical solver, DRC, LVS, SPICE, width-cap or graph-transformer experiment was run during packaging.

This is a private repository snapshot, not a validated release of the full 192-candidate dataset.
