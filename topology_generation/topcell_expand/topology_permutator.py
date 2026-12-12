"""Deterministic TOPCELL Algorithm 1 swaps for small complementary CMOS cells."""

from collections import defaultdict, deque
from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import islice, permutations, product
import json
import re


RAILS = {"nmos_rvt": "VSS", "pmos_rvt": "VDD"}
OUTPUT = "ZN"
PRIMARY = ("AOI22", "OAI22")
FOLLOW_UP = ("AOI211", "OAI211", "AOI221")
NEW_FAMILIES = ('NAND2', 'NAND3', 'NAND4', 'NOR2', 'NOR3', 'NOR4', 'OAI21', 'AOI31', 'OAI31', 'OAI221', 'AOI32', 'OAI32')
FOLLOW_UP = (*FOLLOW_UP, *NEW_FAMILIES)
GROUPS = {
    'NAND2': (('A', 'B'),),
    'NAND3': (('A', 'B', 'C'),),
    'NAND4': (('A', 'B', 'C', 'D'),),
    'NOR2': (('A', 'B'),),
    'NOR3': (('A', 'B', 'C'),),
    'NOR4': (('A', 'B', 'C', 'D'),),
    'OAI21': (('A1', 'A2'), ('B',)),
    'AOI31': (('A1', 'A2', 'A3'), ('B',)),
    'OAI31': (('A1', 'A2', 'A3'), ('B',)),
    'OAI221': (('A1', 'A2'), ('B1', 'B2'), ('C',)),
    'AOI32': (('A1', 'A2', 'A3'), ('B1', 'B2')),
    'OAI32': (('A1', 'A2', 'A3'), ('B1', 'B2')),

    "AOI21": (("A1", "A2"), ("B",)),
    "AOI22": (("A1", "A2"), ("B1", "B2")),
    "OAI22": (("A1", "A2"), ("B1", "B2")),
    "AOI211": (("A1", "A2"), ("B",), ("C",)),
    "OAI211": (("A1", "A2"), ("B",), ("C",)),
    "AOI221": (("A1", "A2"), ("B1", "B2"), ("C",)),
}


@dataclass(frozen=True)
class Mos:
    name: str
    drain: str
    gate: str
    source: str
    bulk: str
    model: str
    parameters: tuple

    def cdl(self):
        return " ".join((self.name, self.drain, self.gate, self.source, self.bulk,
                         self.model, *self.parameters))


def cdl_block(library, cell):
    pattern = rf"(?ms)^\.SUBCKT[ \t]+{re.escape(cell)}(?=[ \t])[^\n]*\n.*?^\.ENDS[^\n]*$"
    blocks = re.findall(pattern, library)
    if len(blocks) != 1:
        raise ValueError(f"Expected one CDL subcircuit for {cell}, found {len(blocks)}")
    return blocks[0] + "\n"


def parse_cdl(block):
    lines = [line.split() for line in block.splitlines()
             if line.strip() and not line.lstrip().startswith("*")]
    if (len(lines) < 3 or len(lines[0]) < 3 or lines[0][0] != ".SUBCKT"
            or lines[-1][0] != ".ENDS"):
        raise ValueError("Expected one flat MOS subcircuit")
    pins = tuple(lines[0][2:])
    devices = []
    for row in lines[1:-1]:
        if len(row) != 9 or not row[0].startswith("M"):
            raise ValueError(f"Unsupported CDL device row {row}")
        if {parameter.partition("=")[0] for parameter in row[6:] if "=" in parameter} != {"w", "l", "nfin"}:
            raise ValueError(f"Expected w, l, nfin for {row[0]}")
        devices.append(Mos(*row[:6], tuple(row[6:])))
    if len({d.name for d in devices}) != len(devices) or len(set(pins)) != len(pins):
        raise ValueError("Duplicate CDL instance or pin name")
    return pins, tuple(devices)


def format_cdl(name, pins, devices):
    return "\n".join((f".SUBCKT {name} {' '.join(pins)}", *(d.cdl() for d in devices), ".ENDS", ""))


def cell_inputs(family):
    return tuple(pin for group in GROUPS[family] for pin in group)


def expected_output(family, values):
    groups = GROUPS[family]
    if family.startswith(("AOI", "NAND")):
        return not any(all(values[pin] for pin in group) for group in groups)
    return not all(any(values[pin] for pin in group) for group in groups)


def constructed_seed(family):
    """Build the dual series/parallel networks with the PROBE3 X1 device sizing."""
    inputs = cell_inputs(family)
    devices = []
    for model, rail in RAILS.items():
        start, end = (OUTPUT, rail) if model == "nmos_rvt" else (rail, OUTPUT)
        series_groups = family.startswith(("AOI", "NAND")) == (model == "pmos_rvt")
        prefix = model[0]
        groups = GROUPS[family]
        boundaries = (start, *(f"{prefix}g{i}" for i in range(1, len(groups))), end)
        for index, group in enumerate(groups):
            if series_groups:
                edges = [(boundaries[index], gate, boundaries[index + 1]) for gate in group]
            else:
                path = (start, *(f"{prefix}b{index}_{i}" for i in range(1, len(group))), end)
                edges = list(zip(path, group, path[1:]))
            for up, gate, down in edges:
                drain, source = (up, down) if model == "nmos_rvt" else (down, up)
                devices.append(Mos(f"MM{len(devices)}", drain, gate, source, rail,
                                   model, ("w=46.00n", "l=16n", "nfin=2")))
    return format_cdl(f"{family}_seed", (*inputs, "VDD", "VSS", OUTPUT), devices)


def distances(graph, start):
    """Breadth-first distances including the start vertex at distance zero."""
    found = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in graph.get(node, ()):
            if neighbor not in found:
                found[neighbor] = found[node] + 1
                queue.append(neighbor)
    return found


def verify_logic(family, pins, devices):
    """Check every ideal-switch input case against the family's Boolean expression."""
    inputs = cell_inputs(family)
    reserved = {*inputs, "VDD", "VSS", OUTPUT}
    if len(pins) != len(reserved) or set(pins) != reserved:
        raise ValueError(f"{family}: unexpected pin interface {pins}")
    for d in devices:
        if (d.model not in RAILS or d.bulk != RAILS[d.model] or d.gate not in inputs
                or d.drain == d.source or {d.drain, d.source} & set(inputs)):
            raise ValueError(f"{family}: unsupported static CMOS device {d.name}")
        wrong_rail = "VDD" if d.model == "nmos_rvt" else "VSS"
        if wrong_rail in (d.drain, d.source):
            raise ValueError(f"{family}: {d.name} touches the opposite supply")
    cases = []
    for bits in product((False, True), repeat=len(inputs)):
        values = dict(zip(inputs, bits))
        expected = expected_output(family, values)
        active = defaultdict(set)
        for d in devices:
            if values[d.gate] == (d.model == "nmos_rvt"):
                active[d.drain].add(d.source)
                active[d.source].add(d.drain)
        rails = distances(active, OUTPUT).keys() & {"VDD", "VSS"}
        if "VSS" in distances(active, "VDD") or rails != ({"VDD"} if expected else {"VSS"}):
            raise ValueError(f"{family}: switch-level check failed for {values}, output reaches {sorted(rails)}")
        cases.append({"inputs": values, "output": expected})
    return cases


def topology_ids(family, pins, devices):
    """Exact, colored net/device incidence graph identity under two pin policies."""
    inputs = cell_inputs(family)
    truth = {bits: expected_output(family, dict(zip(inputs, bits)))
             for bits in product((False, True), repeat=len(inputs))}
    pin_maps = []
    for order in permutations(range(len(inputs))):
        if all(output == truth[tuple(bits[i] for i in order)] for bits, output in truth.items()):
            pin_maps.append(dict(zip(inputs, (inputs[i] for i in order))))
    internal = sorted({net for d in devices for net in (d.drain, d.gate, d.source, d.bulk)} - set(pins))
    if len(internal) > 6:
        raise ValueError("Exact canonicalization is limited to six internal nets")
    best = []
    for pin_map in pin_maps:
        encodings = []
        for order in permutations(internal):
            labels = {net: ("internal", i) for i, net in enumerate(order)}
            labels.update((net, ("pin", pin_map.get(net, net))) for net in pins)
            encoded = []
            for d in devices:
                endpoints = (labels[d.drain], labels[d.source])
                if d.model in RAILS:
                    endpoints = tuple(sorted(endpoints))
                encoded.append((d.model, tuple(sorted(d.parameters)), labels[d.gate],
                                labels[d.bulk], endpoints))
            encodings.append(tuple(sorted(encoded)))
        best.append(min(encodings))

    def digest(encoding):
        raw = json.dumps((pins, encoding), separators=(",", ":")).encode()
        return sha256(raw).hexdigest()

    return digest(best[0]), digest(min(best))


class InvalidPivot(ValueError):
    """The selected net cannot support an isolated two-sided swap."""


def diffusion_graph(devices, model):
    """Orient edges by terminal paths, retaining the actual CDL terminal order."""
    rail = RAILS[model]
    start, end = (OUTPUT, rail) if model == "nmos_rvt" else (rail, OUTPUT)
    adjacency = defaultdict(set)
    network = [(i, d) for i, d in enumerate(devices) if d.model == model]
    for _, d in network:
        adjacency[d.drain].add(d.source)
        adjacency[d.source].add(d.drain)
    directions = set()

    def visit(path, seen):
        current = path[-1]
        if current == end:
            directions.update(zip(path, path[1:]))
            return
        for neighbor in adjacency[current] - seen:
            visit((*path, neighbor), seen | {neighbor})

    visit((start,), {start})
    upstream, downstream, edges = defaultdict(set), defaultdict(set), {}
    for index, d in network:
        forward = (d.drain, d.source) in directions
        reverse = (d.source, d.drain) in directions
        if forward == reverse:
            raise ValueError(f"{model}: {d.name} lacks an unambiguous rail-to-output orientation")
        up, down = (d.drain, d.source) if forward else (d.source, d.drain)
        upstream[down].add(up)
        downstream[up].add(down)
        edges[index] = (up, down, forward)
    return upstream, downstream, edges


def nearest_common(neighbors, graph):
    paths = [distances(graph, node) for node in neighbors]
    common = set.intersection(*(set(path) for path in paths))
    if not common:
        raise InvalidPivot("No common boundary")
    scores = {node: (max(path[node] for path in paths), sum(path[node] for path in paths))
              for node in common}
    best = min(scores.values())
    nearest = [node for node, score in scores.items() if score == best]
    if len(nearest) != 1:
        raise InvalidPivot("Ambiguous nearest common boundary")
    return nearest[0]


def swap_pivot(pins, devices, pivot):
    """Apply the four Algorithm 1 endpoint substitutions to an isolated region."""
    models = {d.model for d in devices if pivot in (d.source, d.drain)}
    if pivot in pins or any(pivot in (d.gate, d.bulk) for d in devices) or len(models) != 1:
        raise InvalidPivot(f"{pivot}: expected an internal diffusion net exclusive to one polarity")
    model = models.pop()
    if model not in RAILS:
        raise InvalidPivot(f"{pivot}: unsupported MOS model {model}")
    upstream, downstream, edges = diffusion_graph(devices, model)
    upper_neighbors, lower_neighbors = upstream[pivot], downstream[pivot]
    if not upper_neighbors or not lower_neighbors:
        raise InvalidPivot(f"{pivot}: expected both upstream and downstream neighbors")
    nca = nearest_common(upper_neighbors, upstream)
    ncd = nearest_common(lower_neighbors, downstream)
    if len({nca, pivot, ncd}) != 3:
        raise InvalidPivot(f"{pivot}: overlapping common boundaries")

    upper = distances(downstream, nca).keys() & distances(upstream, pivot).keys()
    lower = distances(downstream, pivot).keys() & distances(upstream, ncd).keys()
    upper_boundary = downstream[nca] & upper
    lower_boundary = upstream[ncd] & lower
    # A region with side taps can change conduction paths when its endpoints move.
    side_taps = any(
        (upstream[node] | downstream[node]) - section
        for section, anchor in ((upper, nca), (lower, ncd))
        for node in section - {anchor, pivot}
    )
    if (upper & lower != {pivot} or side_taps
            or upper_neighbors - upper or lower_neighbors - lower):
        raise InvalidPivot(f"{pivot}: swap region has overlapping paths or side taps")

    updated = list(devices)
    changes = []
    for index, (up, down, drain_first) in edges.items():
        new_up, new_down = up, down
        if up == nca and down in upper_boundary:
            new_up = pivot
        if up == pivot and down in lower_neighbors:
            new_up = nca
        if down == ncd and up in lower_boundary:
            new_down = pivot
        if down == pivot and up in upper_neighbors:
            new_down = ncd
        if (new_up, new_down) != (up, down):
            drain, source = (new_up, new_down) if drain_first else (new_down, new_up)
            old = devices[index]
            updated[index] = replace(old, drain=drain, source=source)
            changes.append({"device": old.name, "before_ds": (old.drain, old.source),
                            "after_ds": (drain, source)})
    return tuple(updated), {
        "pivot": pivot, "model": model, "nca": nca, "ncd": ncd,
        "upper_neighbors": sorted(upper_neighbors), "lower_neighbors": sorted(lower_neighbors),
        "upper_boundary": sorted(upper_boundary), "lower_boundary": sorted(lower_boundary),
        "changes": changes,
    }


def enumerate_candidates(family, pins, seed, limit=100, include_reordered=False):
    """Try seed subsets, optionally testing alternate orders within each polarity."""
    if not 1 <= limit <= 100:
        raise ValueError("The subset budget must be between 1 and 100")
    verify_logic(family, pins, seed)
    internal = sorted({net for d in seed for net in (d.drain, d.source)} - set(pins))
    if len(internal) > 6:
        raise ValueError("Enumeration is limited to six internal diffusion nets")
    for model in RAILS:
        diffusion_graph(seed, model)
    pivots, invalid_pivots = {}, {}
    for net in internal:
        try:
            swapped, edit = swap_pivot(pins, seed, net)
            verify_logic(family, pins, swapped)
        except ValueError as error:
            invalid_pivots[net] = str(error)
        else:
            pivots[net] = edit["model"]

    candidates, rejected = [], []

    def try_order(chosen):
        devices, edits = seed, []
        try:
            for pivot in chosen:
                devices, edit = swap_pivot(pins, devices, pivot)
                verify_logic(family, pins, devices)
                edits.append(edit)
        except ValueError as error:
            rejected.append({"pivots": chosen, "reason": str(error)})
            return None
        return devices, list(chosen), edits

    subsets = []
    for bits in islice(product((False, True), repeat=len(pivots)), limit):
        chosen = tuple(net for net, bit in zip(pivots, bits) if bit)
        subsets.append(chosen)
        candidate = try_order(chosen)
        if candidate is not None:
            candidates.append(candidate)

    subset_generated = len(candidates)
    reordered_attempts = 0
    if include_reordered:
        # Different polarities commute because they only edit disjoint MOS instances.
        def alternate_orders(chosen):
            groups = [[net for net in chosen if pivots[net] == model] for model in RAILS]
            for orders in product(*(permutations(group) for group in groups)):
                if any(tuple(group) != order for group, order in zip(groups, orders)):
                    yield tuple(net for order in orders for net in order)

        seen = {topology_ids(family, pins, d)[0] for d, _, _ in candidates}
        orders = (order for chosen in subsets for order in alternate_orders(chosen))
        for order in islice(orders, limit - len(subsets)):
            reordered_attempts += 1
            candidate = try_order(order)
            if candidate is None:
                continue
            identity, _ = topology_ids(family, pins, candidate[0])
            if identity not in seen:
                seen.add(identity)
                candidates.append(candidate)
    generation = {"eligible_pivots": list(pivots), "invalid_pivots": invalid_pivots,
                  "possible_subsets": 2 ** len(pivots), "attempted_subsets": len(subsets),
                  "subset_candidates": subset_generated, "reordered_attempts": reordered_attempts,
                  "reordered_new_topologies": len(candidates) - subset_generated,
                  "search_budget": limit, "include_reordered": include_reordered,
                  "rejected_orders": rejected}
    return generation, candidates
