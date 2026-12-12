# Additional CMOS seed families

Separate copy of the previously uploaded topology generator/evaluator. Adds NAND2/3/4, NOR2/3/4, OAI21, AOI31/OAI31, OAI221, AOI32/OAI32. Seeds are constructed complementary static CMOS networks with the same X1 device sizing, not retrieved library cells. Existing fixed-order and alternate-order swap rules and six-internal-net limit are unchanged. No BFS state-space enumeration in this package.

Extract into the CPCellUCSD checkout root so `topcell_expand/` is adjacent to `src/`. Run from the Mac host, with Docker container `cpcell` mounted at `/work`.

```
python3 -B -m topcell_expand.evaluate prepare --output ./expanded-prepare
python3 -B -m topcell_expand.evaluate solve --container cpcell --config output/PROBE3_FinFET_2F_4T_4530OF0/SH/config/AOI21_C00.json --budget 20 --output ./expanded-solve
```

The default family list contains only the 12 new functions. `--families` selects a subset. Use a new output directory per invocation. The solver labels are true for exported feasible/optimal layouts, false only for CP-SAT INFEASIBLE, and null for unknown/timeouts/errors. Physical routing is not tested in the chat runtime. No changes to width constraints in this copy.
