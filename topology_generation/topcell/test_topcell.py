from dataclasses import replace
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from topcell.evaluate import label_run, LIBRARY
from topcell.topology_permutator import (
    FOLLOW_UP, PRIMARY, InvalidPivot, Mos, cdl_block, constructed_seed,
    enumerate_candidates, parse_cdl, swap_pivot, topology_ids, verify_logic,
)


class TopologyTests(unittest.TestCase):
    def test_counts_for_small_families(self):
        library = (Path(__file__).resolve().parents[1] / LIBRARY).read_text()
        counts = [(4, 4, 2), (8, 8, 1), (8, 8, 1), (8, 8, 3), (8, 8, 3), (16, 16, 2)]
        for name, expected in zip(("AOI21", *PRIMARY, *FOLLOW_UP), counts):
            with self.subTest(name=name):
                seed = cdl_block(library, name + "_X1") if name in PRIMARY else constructed_seed(name)
                pins, devices = parse_cdl(seed)
                generation, variants = enumerate_candidates(name, pins, devices)
                self.assertEqual(generation["attempted_subsets"], generation["possible_subsets"])
                self.assertEqual(generation["invalid_pivots"], {})
                self.assertEqual(generation["rejected_orders"], [])
                ids = [topology_ids(name, pins, d) for d, _, _ in variants]
                fixed, symmetric = map(set, zip(*ids))
                self.assertEqual((len(variants), len(fixed), len(symmetric)), expected)
                for candidate, _, _ in variants:
                    self.assertEqual(len(verify_logic(name, pins, candidate)), 2 ** (len(pins) - 3))

    def test_follow_up_orders_add_only_new_fixed_pin_graphs(self):
        for name, counts in zip(FOLLOW_UP, ((10, 3, 2), (10, 3, 2), (20, 3, 4))):
            with self.subTest(name=name):
                pins, devices = parse_cdl(constructed_seed(name))
                generation, variants = enumerate_candidates(name, pins, devices, include_reordered=True)
                fixed, symmetric = map(set, zip(*(topology_ids(name, pins, d) for d, _, _ in variants)))
                self.assertEqual((len(fixed), len(symmetric), generation["reordered_new_topologies"]), counts)
                self.assertEqual(len(variants), len(fixed))
                self.assertEqual(generation["rejected_orders"], [])

    def test_canonicalization_preserves_pin_identity_and_device_colors(self):
        pins, devices = parse_cdl(constructed_seed("AOI21"))
        ids = topology_ids("AOI21", pins, devices)
        rename = {"pg1": "test_p", "nb0_1": "test_n"}
        rewritten = [replace(d, name="renamed_" + d.name, drain=rename.get(d.source, d.source),
                             source=rename.get(d.drain, d.drain), parameters=d.parameters[::-1])
                     for d in reversed(devices)]
        self.assertEqual(topology_ids("AOI21", pins, rewritten), ids)
        rename = {"A1": "A2", "A2": "A1"}
        changed_pins = [replace(d, gate=rename.get(d.gate, d.gate)) for d in devices]
        fixed, symmetric = topology_ids("AOI21", pins, changed_pins)
        self.assertNotEqual(fixed, ids[0])
        self.assertEqual(symmetric, ids[1])
        broken_spec = [replace(d, gate="B") if d.gate == "A1" else d for d in devices]
        with self.assertRaisesRegex(ValueError, "switch-level check failed"):
            verify_logic("AOI21", pins, broken_spec)
        resized = [replace(devices[0], parameters=("w=92.00n", "l=16n", "nfin=4")), *devices[1:]]
        self.assertNotEqual(topology_ids("AOI21", pins, resized), ids)

    def test_rejects_non_internal_or_mixed_pivots(self):
        pins, devices = parse_cdl(constructed_seed("AOI21"))
        for pivot in (*pins, "absent"):
            with self.subTest(pivot=pivot), self.assertRaises(InvalidPivot):
                swap_pivot(pins, devices, pivot)
        mixed = (*devices, replace(devices[-1], name="MT", drain="nb0_1"))
        with self.assertRaises(InvalidPivot):
            swap_pivot(pins, mixed, "nb0_1")

    def test_multi_neighbor_regions_in_both_directions_and_attribute_preservation(self):
        pins, devices = parse_cdl(constructed_seed("AOI211"))
        nmos = tuple(d for d in devices if d.model == "nmos_rvt")
        # Pull-up function = ((!A1 && !B) || (!A2 && !B)) && !C.
        # Opposite CDL D/S column order is used on some of its devices.
        pmos = tuple(Mos(f"MP{i}", drain, gate, source, "VDD", "pmos_rvt",
                         ("w=46.00n", "l=16n", f"nfin={i + 1}"))
                     for i, (drain, gate, source) in enumerate((
                         ("u1", "A1", "VDD"), ("u1", "B", "pivot"),
                         ("VDD", "A2", "u2"), ("pivot", "B", "u2"), ("pivot", "C", "ZN"))))
        reverse = {"VDD": "ZN", "ZN": "VDD"}
        mirrored = tuple(replace(d, drain=reverse.get(d.drain, d.drain),
                                 source=reverse.get(d.source, d.source)) for d in pmos)
        for pullup, side in ((pmos, "upper"), (mirrored, "lower")):
            with self.subTest(side=side):
                seed = nmos + pullup
                changed, edit = swap_pivot(pins, seed, "pivot")
                self.assertEqual((edit["nca"], edit["ncd"]), ("VDD", "ZN"))
                self.assertEqual(edit[f"{side}_neighbors"], ["u1", "u2"])
                self.assertEqual(edit[f"{side}_boundary"], ["u1", "u2"])
                self.assertEqual(len(edit["changes"]), 5)
                self.assertEqual(verify_logic("AOI211", pins, seed),
                                 verify_logic("AOI211", pins, changed))
                for old, new in zip(seed, changed):
                    self.assertEqual(old, replace(new, drain=old.drain, source=old.source))
                self.assertNotEqual(topology_ids("AOI211", pins, seed)[0],
                                    topology_ids("AOI211", pins, changed)[0])
                restored, _ = swap_pivot(pins, changed, "pivot")
                self.assertEqual(restored, seed)
        side_tap = replace(pmos[0], name="MT", drain="ZN", source="u1")
        with self.assertRaisesRegex(ValueError, "unambiguous rail-to-output orientation"):
            swap_pivot(pins, nmos + pmos + (side_tap,), "pivot")


class LabelTests(unittest.TestCase):
    def test_solver_status_rules(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for raw, runtime, killed, status, feasible in (
                    ("INFEASIBLE", 0.2, False, "infeasible", False),
                    ("UNKNOWN", 20.0, False, "timeout", None),
                    ("UNKNOWN", 0.2, False, "error", None),
                    ("MODEL_INVALID", 0.2, False, "error", None),
                    ("UNKNOWN", 0.2, True, "timeout", None),
                    ("OPTIMAL", 0.2, False, "error", None)):
                with self.subTest(solver_status=raw, runtime=runtime, killed=killed):
                    (folder / "solver.log").write_text(f"CpSolverResponse summary:\nstatus: {raw}\nwalltime: {runtime}\n")
                    result = label_run(folder, {"runtime_s": runtime, "returncode": 1, "timed_out": killed}, 20)
                    self.assertEqual((result["status"], result["solver_feasible"]), (status, feasible))
                    self.assertIsNone(result["width_cpp"])

    def test_feasible_solution_cost_geometry_and_gap_come_from_artifacts(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "solver.log").write_text(
                "Starting CP-SAT solver v9.15.6755\nCpSolverResponse summary:\nstatus: FEASIBLE\n"
                "objective: 100\nbest_bound: 95\nwalltime: 1\n"
                " Obj#1 cpp = 7\n Obj#4 weighted_wirelength = 6\n")
            (folder / "layout.res").write_text(
                "** Objective value: 100\n** Technology Parameters **\nCOL 5\nTRACK 4\nCPP 45.0\nM0P 24\n")
            with gzip.open(folder / "layout.var.gz", "wt") as file:
                file.write("1    edge_(0, 5, 0)_(1, 5, 0)\n1    edge_(1, 5, 0)_(1, 5, 30)\n")
            row = label_run(folder, {"runtime_s": 2, "returncode": 0, "timed_out": False}, 20)
            self.assertEqual((row["status"], row["solver_feasible"], row["width_cpp"],
                              row["weighted_routing_cost"], row["via_count"], row["absolute_gap"]),
                             ("feasible", True, 5, 6, 1, 5))
            self.assertEqual(row["solver_cpp_objective"], 7)
            self.assertEqual(row["modeled_geometry"]["area_um2"], 0.0324)
            self.assertEqual(row["runtime_s"], 2)
            self.assertEqual(row["solver_wall_time_s"], 1)


if __name__ == "__main__":
    unittest.main()
