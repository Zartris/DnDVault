"""One-pass image tile plans and observation reconciliation (standard library).

Crop bounds use half-open global image pixels [left, top, right, bottom).
Observation coordinates may be fractional and are local to the supplied tile.
No image decoding, networking, or asset-specific data are needed.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import unicodedata


def _axis_starts(size: int, tile: int, overlap: int) -> list[int]:
    starts = [0]
    while starts[-1] + tile < size:
        starts.append(min(starts[-1] + tile - overlap, size - tile))
    return starts


def plan_tiles(width: int, height: int, tile_width: int, tile_height: int, overlap: int) -> dict:
    """Return a deterministic row-major plan covering every source pixel."""
    if any(type(n) is not int or n <= 0 for n in (width, height, tile_width, tile_height)):
        raise ValueError("image and tile dimensions must be positive integers")
    if type(overlap) is not int or not 0 <= overlap < min(tile_width, tile_height):
        raise ValueError("overlap must be an integer >= 0 and smaller than each tile dimension")
    xs = _axis_starts(width, tile_width, overlap)
    ys = _axis_starts(height, tile_height, overlap)
    return {
        "image_size": [width, height],
        "tile_size": [tile_width, tile_height],
        "minimum_overlap_px": overlap,
        "coordinate_convention": "x right, y down; half-open crop bounds",
        "tiles": [
            {
                "tile_id": f"r{r:03d}c{c:03d}",
                "bounds": [x, y, min(x + tile_width, width), min(y + tile_height, height)],
            }
            for r, y in enumerate(ys) for c, x in enumerate(xs)
        ],
    }


def _normal(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("feature kind and label must be strings")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _tolerance(value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError("tolerance must be a positive, finite number")


def _xy_global(tile: dict, xy: list[float]) -> list[float]:
    l, t, r, b = tile["bounds"]
    if len(xy) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in xy):
        raise ValueError(f"invalid xy in {tile['tile_id']}")
    x, y = xy
    # Fractional pixels allowed; the image's right/bottom edges themselves
    # are valid geometry coordinates but outside the raster sample indices.
    if not 0 <= x <= r - l or not 0 <= y <= b - t:
        raise ValueError(f"coordinates outside {tile['tile_id']}: {xy}")
    return [l + x, t + y]


def _cross_tile_pairs(items: list[dict], tolerance: float, tiles: dict) -> list[tuple[int, int]]:
    """Spatially bin compatible features; compare only nearby cross-tile pairs.

    Same named/type features are eligible. Unlabelled points are not safely
    deduplicated; caller should use an explicitly agreed feature identifier.
    """
    cells: dict[tuple, list[int]] = defaultdict(list)
    pairs = []
    for i, current in enumerate(items):
        x, y = current["global_xy"]
        kind, label = current["key"]
        cx, cy = math.floor(x / tolerance), math.floor(y / tolerance)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in cells[(kind, label, cx + dx, cy + dy)]:
                    other = items[j]
                    if current["tile_id"] == other["tile_id"]:
                        continue
                    a, b = tiles[current["tile_id"]]["bounds"], tiles[other["tile_id"]]["bounds"]
                    # Only associate observations in overlapping/adjacent tiles.
                    if max(a[0], b[0]) > min(a[2], b[2]) or max(a[1], b[1]) > min(a[3], b[3]):
                        continue
                    if math.dist(current["global_xy"], other["global_xy"]) <= tolerance:
                        pairs.append((j, i))
        cells[(kind, label, cx, cy)].append(i)
    return pairs


def _tile_index(plan: dict) -> dict:
    return {t["tile_id"]: t for t in plan["tiles"]}


def _require_unique_ids(items: list[dict], key: str) -> None:
    ids = [item[key] for item in items]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError(f"{key} must contain unique nonempty strings")


def merge_points(plan: dict, observations: list[dict], tolerance: float) -> dict:
    """Safely merge cross-tile point duplicates, retaining raw observations.

    Each input: {observation_id, tile_id, kind, label, xy, ...}.
    Ambiguous clusters (two same-tile instances, or transitive-only matches)
    remain separate for review rather than silently collapsing distinct points.
    Canonical coordinates average all global point estimates.
    """
    _tolerance(tolerance)
    _require_unique_ids(observations, "observation_id")
    tiles = _tile_index(plan)
    items = sorted(observations, key=lambda o: o["observation_id"])
    prepared = [
        {**o, "global_xy": _xy_global(tiles[o["tile_id"]], o["xy"]),
         "key": (_normal(o["kind"]), _normal(o["label"]))}
        for o in items
    ]
    edges = defaultdict(set)
    # A blank label is insufficient evidence to merge a point.
    for i, j in _cross_tile_pairs(prepared, tolerance, tiles):
        if prepared[i]["key"][1]:
            edges[i].add(j)
            edges[j].add(i)
    remaining = set(range(len(prepared)))
    groups, warnings = [], []
    while remaining:
        first = min(remaining)
        stack, group = [first], set()
        while stack:
            i = stack.pop()
            if i not in remaining:
                continue
            remaining.remove(i)
            group.add(i)
            stack.extend(edges[i])
        group = sorted(group)
        unique_tiles = len({prepared[i]["tile_id"] for i in group}) == len(group)
        # Require a full compatibility clique, not merely a connected chain.
        clique = all(j in edges[i] for i, j in combinations(group, 2))
        if not unique_tiles or not clique:
            warnings.append({
                "reason": "multiple same-tile or mutually inconsistent candidate observations",
                "observation_ids": [prepared[i]["observation_id"] for i in group],
            })
            groups.extend([i] for i in group)
        else:
            groups.append(group)
    result = []
    for group in groups:
        rows = [prepared[i] for i in group]
        xys = [o["global_xy"] for o in rows]
        result.append({
            "kind": rows[0]["kind"],
            "label": rows[0]["label"],
            "global_xy": [math.fsum(xy[axis] for xy in xys) / len(xys) for axis in (0, 1)],
            "observation_ids": [o["observation_id"] for o in rows],
            "observations": [{k: v for k, v in o.items() if k != "key"} for o in rows],
        })
    return {"points": result, "warnings": warnings}


def flag_line_endpoints(plan: dict, segments: list[dict], tolerance: float, edge_margin: float | None = None) -> dict:
    """List uncertain endpoints near internal tile crop edges.

    Each input: {segment_id, tile_id, kind, label (optional), points:[local_xy,...]}.
    Endpoint candidates of the same kind/name within tolerance in another
    tile receive status candidate/multiple_candidates/non_mutual/unmatched.
    A single mutual candidate is *not* an automatic line stitch. A line
    crossing an overlap can run past an endpoint; unmatched does not imply
    geometrical discontinuity. Original segments stay intact.
    """
    _tolerance(tolerance)
    if edge_margin is None:
        edge_margin = tolerance
    if isinstance(edge_margin, bool) or not isinstance(edge_margin, (int, float)) or not math.isfinite(edge_margin) or edge_margin < 0:
        raise ValueError("edge_margin must be finite and nonnegative")
    _require_unique_ids(segments, "segment_id")
    tiles = _tile_index(plan)
    width, height = plan["image_size"]
    endpoints = []
    global_segments = []
    for segment in sorted(segments, key=lambda s: s["segment_id"]):
        tile = tiles[segment["tile_id"]]
        l, t, r, b = tile["bounds"]
        points = [_xy_global(tile, xy) for xy in segment["points"]]
        if len(points) < 2:
            raise ValueError(f"line segment {segment['segment_id']} needs at least 2 points")
        global_segments.append({**segment, "global_points": points})
        for end, xy in (("start", points[0]), ("end", points[-1])):
            x, y = xy
            crop_edge = (
                (l > 0 and x - l <= edge_margin)
                or (t > 0 and y - t <= edge_margin)
                or (r < width and r - x <= edge_margin)
                or (b < height and b - y <= edge_margin)
            )
            endpoints.append({
                "segment_id": segment["segment_id"],
                "tile_id": segment["tile_id"],
                "end": end,
                "global_xy": xy,
                "near_internal_crop_edge": crop_edge,
                "key": (_normal(segment["kind"]), _normal(segment.get("label", ""))),
            })
    edges = defaultdict(set)
    for i, j in _cross_tile_pairs(endpoints, tolerance, tiles):
        edges[i].add(j)
        edges[j].add(i)
    audit = []
    for i, ep in enumerate(endpoints):
        if not ep["near_internal_crop_edge"]:
            continue
        choices = sorted(edges[i])
        if not choices:
            status = "unmatched"
        elif len(choices) > 1:
            status = "multiple_candidates"
        elif len(edges[choices[0]]) > 1:
            status = "non_mutual"
        else:
            status = "candidate"
        audit.append({
            **{k: v for k, v in ep.items() if k != "key"},
            "status": status,
            "candidates": [
                {"segment_id": endpoints[j]["segment_id"], "end": endpoints[j]["end"],
                 "tile_id": endpoints[j]["tile_id"],
                 "global_xy": endpoints[j]["global_xy"],
                 "distance_px": math.dist(ep["global_xy"], endpoints[j]["global_xy"])}
                for j in choices
            ],
        })
    return {"segments": global_segments, "endpoint_audit": audit}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    for arg in ("width", "height", "tile_width", "tile_height", "overlap"):
        plan.add_argument(arg, type=int)
    merge = sub.add_parser("merge")
    merge.add_argument("plan", type=Path)
    merge.add_argument("observations", type=Path, help="JSON object with points and/or segments")
    merge.add_argument("--tolerance", type=float, required=True)
    merge.add_argument("--edge-margin", type=float)
    args = parser.parse_args()
    if args.command == "plan":
        result = plan_tiles(args.width, args.height, args.tile_width, args.tile_height, args.overlap)
    else:
        tile_plan = json.loads(args.plan.read_text())
        data = json.loads(args.observations.read_text())
        result = {
            **merge_points(tile_plan, data.get("points", []), args.tolerance),
            **flag_line_endpoints(tile_plan, data.get("segments", []), args.tolerance, args.edge_margin)
        }
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
