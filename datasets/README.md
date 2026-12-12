# Data inventory

| Path | Provenance | Use |
|---|---|---|
| `raw/followup_40.json` | Original full solver manifest | 40 recorded labels; 3 families |
| `raw/primary_16_relabeled.json` | Corrected original solver manifest | 16 recorded labels; 2 families |
| `archive/primary_16_before_relabel.json` | Earlier superseded manifest | Historical only; do not train on it |
| `processed/archived_56_solver_labels.csv` | Extracted from the two current archived JSON files | 56 rows; all solver-feasible |
| `processed/expansion_124_console_labels.csv` | Parsed from the expansion terminal output | 124 rows; 121 feasible, 3 unknown; no original topology hashes |
| `regenerated/followup_40/` | Recreated from original generator, verified against original CDL SHA-256 and fixed-pin IDs | 40 exact CDL matches |
| `regenerated/expansion_124/` | Recreated from supplied expanded generator and compared to reported family counts | 124 logic-verified candidate inputs; original identity-to-label join not yet verified |
| `regenerated/index.csv` | SHA-256 and canonical IDs of regenerated inputs | Use to verify imports |

The pilot also contains an intentional copy of the 40-graph source manifest to remain standalone. Do not count it as additional data. Do not combine superseded or repeated runs as independent observations. The original AOI21 starter has placeholder device models and blank physical labels.

The 192-candidate reported total includes 12 additional BFS/control candidates relative to the archived 56; their full final records and the 124-candidate expanded JSON are missing. Until those files are imported, the 192 figure is a reported aggregate, not a complete ML dataset. Do not join expansion console labels to regenerated graphs by candidate name alone for scientific claims; verify canonical IDs and original hashes first. Preserve raw labels and unknowns.

Group splits by Boolean function (and pin-renaming equivalence where applicable); track symmetry classes. A random row split may leak equivalent designs. No delay/power labels, nor proven negative feasibility labels, are included.
