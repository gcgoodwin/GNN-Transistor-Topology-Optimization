"""Generate and evaluate verified CMOS topology variants with CPCellUCSD."""

import argparse
import base64
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess

from .topology_permutator import (
    FOLLOW_UP, PRIMARY, NEW_FAMILIES, cdl_block, constructed_seed, enumerate_candidates,
    format_cdl, parse_cdl, topology_ids, verify_logic,
)


TECHNOLOGY = "PROBE3_FinFET_2F_4T_4530OF0"
LIBRARY = "input/cdl/PROBE3_2F4T.cdl"
LAYER = f"input/config/{TECHNOLOGY}.layer"
TRACKS = 4
ARTIFACTS = {"layout.res": "result/{cell}.res", "layout.var.gz": "result/{cell}.var",
             "layout.pinlayout": "pinLayouts/{cell}.pinlayout"}

# All solver writes are confined to a fresh temporary directory in the container.
DOCKER_JOB = r"""
import base64
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

job = json.load(sys.stdin)
with TemporaryDirectory(prefix="topcell-") as directory:
    root = Path(directory)
    for name, contents in job["inputs"].items():
        (root / name).write_bytes(base64.b64decode(contents))
    out = root / "output"
    (out / "result").mkdir(parents=True)
    command = [sys.executable, "-u", "-m", "src.main", "--mode", "spnr", "--tech", "FinFET",
               "--layer", str(root / "technology.layer"), "--lib_name", job["technology"],
               "--track", str(job["tracks"]), "--height_config", "SH",
               "--cell_config", str(root / "config.json"), "--netlist", str(root / "candidate.cdl"),
               "--cell_names", job["cell"], "--output_dir", str(out),
               "--flag_log_constraints", "False"]
    start = monotonic()
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=job["process_budget_s"])
        returncode, timed_out, log = result.returncode, False, result.stdout
    except subprocess.TimeoutExpired as error:
        returncode, timed_out, log = None, True, error.stdout or b""
    runtime = monotonic() - start
    files = {"solver.log": log}
    for name, relative in job["artifacts"].items():
        path = out / relative
        if path.is_file():
            data = path.read_bytes()
            files[name] = gzip.compress(data, mtime=0) if name.endswith(".gz") else data
    print(json.dumps({"returncode": returncode, "command": command, "timed_out": timed_out,
                      "runtime_s": runtime,
                      "files": {name: base64.b64encode(data).decode() for name, data in files.items()}}))
"""


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    temporary.replace(path)


def link(path, root):
    return {"path": path.relative_to(root).as_posix(), "sha256": sha256(path.read_bytes()).hexdigest()}


def docker(container, *args, input_text=None):
    return subprocess.run(["docker", "exec", "-i", "-w", "/work", "-e", "PYTHONDONTWRITEBYTECODE=1",
                           container, *args], input=input_text, capture_output=True, text=True)


def docker_environment(repo, name):
    result = subprocess.run(["docker", "inspect", name], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Docker inspect failed: {result.stderr.strip()}")
    info, = json.loads(result.stdout)
    if not info["State"]["Running"] or not any(
            m["Type"] == "bind" and m["Destination"] == "/work" and Path(m["Source"]).resolve() == repo
            for m in info["Mounts"]):
        raise ValueError("Expected a running Docker container with this checkout mounted at /work")
    runtime = docker(name, "python3", "-c",
                     "import json, os, platform, sys; from importlib.metadata import distributions;"
                     "print(json.dumps(dict(python=sys.version, platform=platform.platform(),"
                     "cpus=os.cpu_count(), packages={d.metadata['Name']:d.version for d in distributions()})))")
    if runtime.returncode:
        raise RuntimeError(f"Could not identify Docker runtime: {runtime.stderr.strip()}")
    return {"container": name, "image_id": info["Image"], **json.loads(runtime.stdout)}


def run_candidate(container, record, root, folder, process_budget_s):
    inputs = {"candidate.cdl": root / record["cdl"]["path"],
              "technology.layer": root / "technology.layer", "config.json": root / "config.json"}
    job = {"cell": record["candidate"], "technology": TECHNOLOGY, "tracks": TRACKS,
           "process_budget_s": process_budget_s,
           "inputs": {name: base64.b64encode(path.read_bytes()).decode() for name, path in inputs.items()},
           "artifacts": {name: pattern.format(cell=record["candidate"]) for name, pattern in ARTIFACTS.items()}}
    run = docker(container, "python3", "-c", DOCKER_JOB, input_text=json.dumps(job))
    if run.returncode:
        (folder / "docker-error.log").write_text(run.stderr)
        raise RuntimeError(f"Docker worker exited {run.returncode}: {run.stderr.strip()}")
    result = json.loads(run.stdout)
    files = result.pop("files")
    if "solver.log" not in files or set(files) - {"solver.log", *ARTIFACTS}:
        raise ValueError("Unexpected solver artifact manifest")
    for name, data in files.items():
        (folder / name).write_bytes(base64.b64decode(data, validate=True))
    write_json(folder / "process.json", result)
    return result


def parse_solver_log(log):
    _, marker, report = log.rpartition("CpSolverResponse summary:")
    fields = dict(re.findall(r"^(status|objective|best_bound|walltime):\s*(\S+)", report, re.M)) if marker else {}
    components = {name: int(value) for name, value in re.findall(
        r"^\s*Obj#\d+\s+(\w+)\s*=\s*(-?\d+)", report, re.M)}
    version = re.findall(r"^Starting CP-SAT solver v(\S+)", log, re.M)

    def number(key):
        value = float(fields[key]) if key in fields else None
        return value if value is not None and math.isfinite(value) else None

    status = fields.get("status")
    solution = status in {"OPTIMAL", "FEASIBLE"}
    return {"solver_status": status, "solver_version": version[-1] if version else None,
            "solver_wall_time_s": number("walltime"), "objective": number("objective") if solution else None,
            "best_bound": number("best_bound") if solution else None,
            "objective_components": components if solution else {}}


EDGE = re.compile(r"^1\s+edge_\((-?\d+),\s*(-?\d+),\s*(-?\d+)\)_\((-?\d+),\s*(-?\d+),\s*(-?\d+)\)\s*$", re.M)


def routing_metrics(variables):
    edges = set()
    vias = Counter()
    wires = Counter()
    for match in EDGE.finditer(variables):
        layer, row, col, layer2, row2, col2 = map(int, match.groups())
        edge = tuple(sorted(((layer, row, col), (layer2, row2, col2))))
        if edge in edges:
            raise ValueError("Duplicate active routing edge")
        edges.add(edge)
        if layer == layer2:
            wires[str(layer)] += 1
        else:
            vias[f"{min(layer, layer2)}-{max(layer, layer2)}"] += 1
    if not edges:
        raise ValueError("No active routing edges in solution")
    via_count = sum(vias.values())
    return {"via_count": via_count, "vias_by_layer_index_pair": dict(vias),
            "wire_edges_by_layer_index": dict(wires),
            "recomputed_weighted_routing_cost": sum(wires.values()) + 5 * via_count}


def modeled_geometry(result, cpp):
    """Read the same technology values as CPCellUCSD's FinFET Single Height GDS writer."""
    _, separator, section = result.partition("** Technology Parameters **")
    if not separator:
        return None
    fields = dict(re.findall(r"^(COL|TRACK|CPP|M0P)\s+(\d+(?:\.\d+)?)\s*$", section, re.M))
    if fields.keys() != {"COL", "TRACK", "CPP", "M0P"}:
        return None
    col, track, pitch, m0_pitch = (float(fields[key]) for key in ("COL", "TRACK", "CPP", "M0P"))
    if col != cpp // 2 + 2 or track != TRACKS or pitch <= 0 or m0_pitch <= 0:
        raise ValueError("Result geometry disagrees with the CPP objective or technology setup")
    width_nm, height_nm = col * pitch, (track + 2) * m0_pitch
    return {"width_cpp": int(col), "width_nm": width_nm, "height_nm": height_nm,
            "area_um2": width_nm * height_nm / 1e6,
            "source": "CPCellUCSD SH GDS boundary formula applied to layout.res"}


def label_run(folder, process, budget_s):
    parsed = parse_solver_log((folder / "solver.log").read_text(errors="replace"))
    status = parsed["solver_status"]
    observed_time = parsed["solver_wall_time_s"]
    row = {**parsed, "runtime_s": process["runtime_s"], "process_exit_code": process["returncode"],
           "status": "error", "reason": None, "solver_feasible": None, "width_cpp": None,
           "solver_cpp_objective": parsed["objective_components"].get("cpp"),
           "weighted_routing_cost": None, "via_count": None, "modeled_geometry": None,
           "routing_metrics": None, "absolute_gap": None,
           "physical_verification": {"drc": "not_run", "lvs": "not_run"}}

    if status == "INFEASIBLE":
        row.update(status="infeasible", solver_feasible=False)
    elif status in {"OPTIMAL", "FEASIBLE"}:
        try:
            result = (folder / "layout.res").read_text()
            with gzip.open(folder / "layout.var.gz", "rt") as variables:
                routing = routing_metrics(variables.read())
            cpp = parsed["objective_components"]["cpp"]
            cost = parsed["objective_components"]["weighted_wirelength"]
            objective = re.search(r"^\*\* Objective value: (\S+)", result, re.M)
            if not objective or float(objective[1]) != parsed["objective"]:
                raise ValueError("Saved objective disagrees with the solver log")
            if cost != routing["recomputed_weighted_routing_cost"]:
                raise ValueError("Saved active-edge routing cost disagrees with the solver log")
            if process["returncode"] != 0:
                raise ValueError("Solver process failed while exporting a solution")
            bound = parsed["best_bound"]
            gap = parsed["objective"] - bound if bound is not None else None
            if gap is not None and gap < -1e-6:
                raise ValueError("Solver lower bound exceeds the objective")
            geometry = modeled_geometry(result, cpp)
            row.update(status=status.lower(), solver_feasible=True,
                       width_cpp=geometry["width_cpp"] if geometry else None,
                       weighted_routing_cost=cost, via_count=routing["via_count"],
                       routing_metrics=routing, modeled_geometry=geometry,
                       absolute_gap=max(gap, 0.0) if gap is not None else None)
        except (OSError, KeyError, ValueError) as error:
            reason = str(error)
            if process["timed_out"]:
                row["status"] = "timeout"
                reason = f"Process deadline reached during solution export ({reason})"
            row["reason"] = reason
    elif process["timed_out"]:
        row.update(status="timeout", reason="Process deadline reached")
    elif status == "UNKNOWN" and observed_time is not None and observed_time >= budget_s - 0.1:
        row.update(status="timeout", reason="Solver returned UNKNOWN at its time limit")
    else:
        row["reason"] = f"No usable solver result ({status or 'no CP-SAT status'})"
    return row


def generate_family(repo, root, family):
    if family in PRIMARY:
        source = f"{family}_X1"
        seed = cdl_block((repo / LIBRARY).read_text(), source)
        seed_origin = f"{LIBRARY}:{source}"
    else:
        seed = constructed_seed(family)
        seed_origin = "Complementary CMOS construction with PROBE3 X1 device sizing"
    directory = root / family
    directory.mkdir()
    seed_path = directory / "seed.cdl"
    seed_path.write_text(seed)
    pins, devices = parse_cdl(seed)
    generation, variants = enumerate_candidates(family, pins, devices,
                                                include_reordered=family in FOLLOW_UP)
    candidates = []
    groups = {"fixed_pin": {}, "symmetric_pin": {}}
    for index, (devices, pivots, edits) in enumerate(variants):
        name = f"{family}_C{index:02d}"
        cdl = format_cdl(name, pins, devices)
        exported_pins, exported_devices = parse_cdl(cdl)
        truth = verify_logic(family, exported_pins, exported_devices)
        fixed, symmetric = topology_ids(family, exported_pins, exported_devices)
        folder = directory / name
        folder.mkdir()
        path = folder / "candidate.cdl"
        path.write_text(cdl)
        candidates.append({"candidate": name, "cdl": link(path, root), "pivots": pivots, "swaps": edits,
                           "fixed_pin_topology_id": fixed, "symmetric_pin_topology_id": symmetric,
                           "switch_level": "passed", "truth_table": truth})
        for kind, identity in (("fixed_pin", fixed), ("symmetric_pin", symmetric)):
            groups[kind].setdefault(identity, []).append(name)
    return {"seed": link(seed_path, root), "seed_origin": seed_origin, "generation": generation,
            "candidates": candidates, "topology_groups": groups,
            "solve_plan": sorted(group[0] for group in groups["fixed_pin"].values()), "realizations": []}


def summarize(family):
    runs = family["realizations"]
    costs = [row["weighted_routing_cost"] for row in runs if row["weighted_routing_cost"] is not None]
    known = [row["solver_feasible"] for row in runs]
    return {"generated": len(family["candidates"]), "fixed_pin_unique": len(family["solve_plan"]),
            "symmetric_pin_unique": len(family["topology_groups"]["symmetric_pin"]),
            "routable": known.count(True), "unroutable": known.count(False),
            "statuses": dict(Counter(row["status"] for row in runs)),
            "widths_cpp": sorted({row["width_cpp"] for row in runs if row["width_cpp"] is not None}),
            "routing_cost_range": [min(costs), max(costs)] if costs else None,
            "routing_cost_histogram": dict(sorted(Counter(costs).items()))}


def evaluate(args):
    repo = args.cpcell.resolve(strict=True)
    root = args.output.resolve()
    container_info = docker_environment(repo, args.container) if args.mode == "solve" else None
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "dataset.json"
    layer = root / "technology.layer"
    layer.write_bytes((repo / LAYER).read_bytes())
    provenance = {"technology": TECHNOLOGY, "layer": link(layer, root), "tracks": TRACKS,
                  "height_config": "SH", "tech": "FinFET", "mode": "spnr", "docker": container_info,
                  "checkout_commit": subprocess.check_output(
                      ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
                  "source_sha256": {p.relative_to(repo).as_posix(): sha256(p.read_bytes()).hexdigest()
                                    for p in sorted((repo / "src").rglob("*.py"))},
                  "pipeline_sha256": {p.name: sha256(p.read_bytes()).hexdigest()
                                      for p in (Path(__file__), Path(__file__).with_name("topology_permutator.py"))},
                  "library_sha256": sha256((repo / LIBRARY).read_bytes()).hexdigest()}
    if args.mode == "solve":
        config_path = root / "config.json"
        raw_config = args.config.read_bytes()
        config = json.loads(raw_config)
        config["max_time"].update(value=True, time=args.budget)
        write_json(config_path, config)
        provenance.update(config=link(config_path, root),
                          base_config_sha256=sha256(raw_config).hexdigest(),
                          solver_budget_s=args.budget, process_budget_s=args.budget + 60)
    dataset = {"schema_version": 1, "mode": args.mode, "provenance": provenance,
               "families": {}, "complete": False}
    has_errors = False
    for name in args.families:
        family = generate_family(repo, root, name)
        dataset["families"][name] = family
        family["summary"] = summarize(family)
        write_json(manifest_path, dataset)
        print(f"{name}: {family['summary']}", flush=True)
        if args.mode == "prepare":
            continue
        plan = set(family["solve_plan"])
        for record in family["candidates"]:
            cell = record["candidate"]
            if cell not in plan:
                continue
            folder = (root / record["cdl"]["path"]).parent / "solve"
            folder.mkdir()
            try:
                process = run_candidate(args.container, record, root, folder, provenance["process_budget_s"])
                row = label_run(folder, process, args.budget)
            except (OSError, ValueError, RuntimeError) as error:
                row = {"status": "error", "reason": str(error), "solver_feasible": None,
                       "width_cpp": None, "weighted_routing_cost": None, "via_count": None, "runtime_s": None,
                       "physical_verification": {"drc": "not_run", "lvs": "not_run"}}
            row.update(candidate=cell, fixed_pin_topology_id=record["fixed_pin_topology_id"],
                       symmetric_pin_topology_id=record["symmetric_pin_topology_id"],
                       artifacts={p.name: link(p, root) for p in sorted(folder.iterdir())})
            has_errors |= row["status"] == "error"
            family["realizations"].append(row)
            family["summary"] = summarize(family)
            write_json(manifest_path, dataset)
            print(f"  {cell}: {row['status']} width_CPP={row['width_cpp']} W={row['weighted_routing_cost']} "
                  f"vias={row['via_count']}" + (f" ({row['reason']})" if row["reason"] else ""), flush=True)
        print(f"{name} evaluated: {family['summary']}", flush=True)
    dataset["complete"] = True
    dataset["has_errors"] = has_errors
    write_json(manifest_path, dataset)
    return not has_errors


def relabel(root):
    original = root / "dataset.json"
    manifest = json.loads(original.read_text())
    if manifest["mode"] != "solve" or not manifest["complete"]:
        raise ValueError("Relabeling requires a completed solve manifest")
    budget = manifest["provenance"]["solver_budget_s"]
    for family in manifest["families"].values():
        for index, record in enumerate(family["realizations"]):
            artifacts = record["artifacts"]
            for artifact in artifacts.values():
                path = root / artifact["path"]
                if link(path, root) != artifact:
                    raise ValueError(f"Artifact hash mismatch: {path}")
            if "process.json" not in artifacts:
                continue
            process_path = root / artifacts["process.json"]["path"]
            row = label_run(process_path.parent, json.loads(process_path.read_text()), budget)
            row.update({key: record[key] for key in
                        ("candidate", "fixed_pin_topology_id", "symmetric_pin_topology_id", "artifacts")})
            family["realizations"][index] = row
        family["summary"] = summarize(family)
    manifest["has_errors"] = any(row["status"] == "error" for family in manifest["families"].values()
                                 for row in family["realizations"])
    manifest["relabel_provenance"] = {"original_manifest": link(original, root),
                                      "labeler_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}
    path = root / "dataset.relabeled.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path, manifest)
    return not manifest["has_errors"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "solve", "relabel"))
    parser.add_argument("--families", nargs="+", choices=("AOI21", *PRIMARY, *FOLLOW_UP), default=list(NEW_FAMILIES))
    parser.add_argument("--cpcell", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True, help="New dataset directory, or existing run for relabel")
    parser.add_argument("--container", default="cpcell")
    parser.add_argument("--config", type=Path, help="Shared base config for every fresh solver run")
    parser.add_argument("--budget", type=int, default=20, help="CP-SAT seconds per candidate")
    args = parser.parse_args()
    if args.mode == "solve" and args.config is None:
        parser.error("solve requires --config")
    if args.budget < 1 or len(set(args.families)) != len(args.families):
        parser.error("Use a positive budget and list each family once")
    try:
        success = relabel(args.output.resolve()) if args.mode == "relabel" else evaluate(args)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    if not success:
        parser.exit(1, f"One or more solver runs failed. See {args.output / 'dataset.json'}\n")


if __name__ == "__main__":
    main()
