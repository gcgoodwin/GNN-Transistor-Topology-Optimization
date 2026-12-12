# TOPCELL topology experiments

This experiment generates and checks flat complementary CMOS transistor netlists, then solves each fixed-pin topology with CPCellUCSD. It uses the PROBE3 FinFET single-height, four-track setup.

## Algorithm 1 comparison

| Step | Original `topology_permutator.py` | This implementation |
| --- | --- | --- |
| Pivot validity | Required an internal diffusion net touching exactly one transistor polarity, with an incoming and outgoing group. | Retains those checks and rejects gate and bulk nets. Tracks rejected pivots and swap orders. |
| Connectivity | Read upstream and downstream endpoints directly from CDL terminal roles and checked transistors incident to the pivot. | Builds a directed diffusion graph for each polarity. Orients PMOS from VDD to ZN and NMOS from ZN to VSS using terminal-to-terminal paths. Both source/drain column conventions occur in the PROBE3 CDL. |
| Swap region | Required exactly one distinct neighbor on each side. These two nets were the boundaries. | Uses BFS from every upstream neighbor in reverse and every downstream neighbor forward. Finds a shared boundary on each side, then selects the adjacent nets on the directed paths between that boundary and the pivot. |
| Rewiring | Swapped the two groups incident to the pivot. | Applies the four endpoint substitutions from Algorithm 1 using normalized upstream/downstream roles. Writes each changed endpoint back to its original CDL column and preserves names, gates, bulks, models, and parameters. |
| Enumeration and identity | Tried the binary choices over seed pivots, replaying eligible pivots in sorted net order. Deduplicated labeled transistor lists. | Revalidates the graph and function after every edit. Records fixed-pin graph identity and Boolean input symmetry separately. |

The paper leaves graph orientation, BFS tie-breaking, and swap order underspecified. The implementation requires one consistent orientation for each device along all simple terminal paths and supports at most six internal diffusion nets. It ranks common boundaries by maximum BFS distance and then total distance. A residual tie, overlapping regions, or an interior side tap makes the pivot ineligible. A parallel branch attached only at the two outer boundaries stays outside the swap. [TOPCELL Sections 4.2–4.3](https://arxiv.org/html/2604.14237v1#S4.SS2)

The primary experiments use the `AOI22_X1` and `OAI22_X1` seeds from `input/cdl/PROBE3_2F4T.cdl`. The follow-ups use constructed complementary networks with the same X1 sizing. All families try each binary subset of valid seed pivots in sorted net order. The follow-ups also try alternative orders within each polarity because adjacent swaps can fail to commute. The two polarities edit disjoint device sets, so their interleavings need no separate search. The dataset keeps the first alternate order for each new fixed-pin topology and records the number of attempts. The run is bounded to 100 attempts per family, with each seed pivot used at most once per order.

Graph identity ignores instance order, instance names, internal net names, and source/drain order for the supported symmetric MOS models. Each encoding retains device multiplicity, model, parameters, gate, bulk, diffusion endpoints, and the external pin interface. Symmetry additionally allows permutations of the input pins that preserve the full Boolean truth table. The solver evaluates every unique fixed-pin graph. The truth-table check uses bidirectional ideal switches and checks for floating outputs and supply shorts on every input assignment.

## Run the experiment

Run these commands from the CPCellUCSD checkout root. Use new output directories for each run.

```sh
python3 -B -m unittest -v topcell.test_topcell
python3 -B -m topcell.evaluate prepare --output ./topcell-prepare
python3 -B -m topcell.evaluate solve \
  --families AOI22 OAI22 AOI211 OAI211 AOI221 \
  --container cpcell \
  --config output/PROBE3_FinFET_2F_4T_4530OF0/SH/config/AOI21_C00.json \
  --budget 20 \
  --output ./topcell-solve
```

The solver command expects the existing Docker bind mount at `/work`. It stages inputs and outputs in a temporary container directory and copies the artifacts back. The manifest includes seeds, exported CDL and truth tables, edits, fixed-pin and symmetry groups, run summaries, the effective config and layer file, and hashes of inputs, solver source and run artifacts. The recorded command and runtimes are per candidate. The supplied study used the archived AOI21 solver config with the 20-second CP-SAT limit enabled and a separate 80-second subprocess limit. The seed is 32 and CP-SAT uses six workers, so a time-limited incumbent can vary across repeats.

To recompute labels from an existing complete run, use `python3 -B -m topcell.evaluate relabel --output ./topcell-solve`. This checks the saved artifact hashes and writes `dataset.relabeled.json` alongside the original manifest.

## Label meanings

- `solver_feasible` is true for a completed solution export and false for CP-SAT `INFEASIBLE` within this model and its constraints. Timeouts, execution errors, and unusable exports carry a null feasibility label. Raw CP-SAT status is retained.
- `width_cpp` reads `COL` in the result file, which the SH GDS writer uses as the number of physical pitches. The solver's raw `cpp` objective is a placement index. CPCellUCSD writes `COL = cpp // 2 + 2`. Modeled area uses `COL × CPP_pitch × (TRACK + 2) × M0_pitch`. The pipeline records the underlying dimensions.
- Weighted routing cost and via count refer to CPCellUCSD's routing graph. The parser checks the cost against active wire edges plus five times active interlayer edges. The recorded solver objective and bound describe the full weighted objective.
- `runtime_s` measures the solver subprocess including model construction and output export. `solver_wall_time_s` measures CP-SAT solve time. The saved feasibility and geometry are solver and layout-model results. Independent DRC, LVS, delay, and power measurements are outside this experiment.
