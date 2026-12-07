"""Historical move-order constraints, not an execution schedule.

Only selected, already visible draft candidates are considered. No filesystem,
native identity, document-reference or authorization claims are made.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from . import placement


def historical_move_graph(candidates: Sequence[dict]) -> dict:
    """Derive deterministic prerequisite layers for exact path occupancy only.

    An edge from A to B means B's target is A's historical source. A must
    vacate first in the hypothetical model. Never remove any existing blocker.
    """
    result = {
        "status": "empty", "operation_count": len(candidates),
        "edge_count": 0, "conflict_count": 0, "cycle_count": 0,
        "layers": [], "execution_authorized": False,
    }
    if not candidates:
        return result
    if len(candidates) > placement.MAX_CANDIDATES:
        return {**result, "status": "limit"}
    ids = [row["item_id"] for row in candidates]
    sources = [placement._key(row["source_path"]) for row in candidates]
    targets = [placement._key(row["target_path"]) for row in candidates]
    if len(set(ids)) != len(ids):
        return {**result, "status": "invalid"}
    source_counts, target_counts = Counter(sources), Counter(targets)
    source_rows = dict(zip(sources, candidates, strict=True))
    predecessors: dict[str, set[str]] = {item: set() for item in ids}
    conflicts = set()
    for row, origin, target in zip(candidates, sources, targets, strict=True):
        item = row["item_id"]
        blockers = set(row["blockers"])
        if (source_counts[origin] != 1 or target_counts[target] != 1
                or origin == target or blockers.intersection({
                    "explicit_operation_denial", "link_identity_unverified",
                    "ambiguous_source_spelling", "candidate_target_collision",
                })):
            conflicts.add(item)
            continue
        occupant = source_rows.get(target)
        if occupant is None:
            if "observed_target_collision" in blockers:
                conflicts.add(item)
        elif (source_counts[target] != 1
              or occupant["source_path"] != row["target_path"]):
            # Portable equivalence is a conflict, not a native identity.
            conflicts.add(item)
        else:
            predecessors[item].add(occupant["item_id"])
    result["edge_count"] = sum(map(len, predecessors.values()))
    result["conflict_count"] = len(conflicts)
    if conflicts:
        return {**result, "status": "structural_conflict"}
    # Unique sources and targets imply at most one incoming and outgoing
    # edge per node. Any nodes remaining after Kahn layering are on cycles.
    pending = set(ids)
    layers = []
    while pending:
        ready = sorted(item for item in pending if not predecessors[item] & pending)
        if not ready:
            return {**result, "status": "cycle", "cycle_count": len(pending)}
        layers.append(ready)
        pending.difference_update(ready)
    return {**result, "status": "hypothetical_order", "layers": layers}
