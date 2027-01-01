"""Read-only, image-free queries over the regional reference JSON."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def search(root, term=None, region=None, category=None):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    needle = term.casefold().strip() if term else None
    results = []
    for entry in manifest["regions"]:
        if region and entry["id"] != region:
            continue
        data = json.loads((root / entry["path"]).read_text(encoding="utf-8"))
        for feature in data["features"]:
            if category and feature["category"] != category:
                continue
            terms = [feature["id"], feature["name"], *feature.get("aliases", [])]
            if needle and not any(needle in text.casefold() for text in terms):
                continue
            results.append({"region": entry["id"], **feature})
    # A specific known name or ID wins over broader substring matches (e.g. Neverwinter versus Neverwinter Wood).
    if needle:
        exact=[f for f in results if any(needle==x.casefold() for x in [f["name"],f["id"],*f.get("aliases",[])])]
        if exact: results=exact
    return {"dataset_status": manifest["status"], "coordinate_system": manifest["coordinate_system"], "results": results}

def segment_distance(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    denom = dx*dx + dy*dy
    t = max(0, min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/denom)) if denom else 0
    return math.dist(p, (a[0]+t*dx, a[1]+t*dy))

def line_distance(p, points):
    return min(segment_distance(p, a, b) for a,b in zip(points, points[1:]))

def in_ring(p, ring):
    inside = False
    for a,b in zip(ring, ring[1:]):
        if (a[1]>p[1]) != (b[1]>p[1]):
            if p[0] < (b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]:
                inside = not inside
    return inside

def polygon_distance(p, polygon):
    if in_ring(p, polygon[0]) and not any(in_ring(p, ring) for ring in polygon[1:]):
        return 0.0
    return min(line_distance(p, ring) for ring in polygon)

def geometry_distance(p, geometry):
    if geometry is None:
        return None
    t, c = geometry["type"], geometry["coordinates"]
    if t == "Point": return math.dist(p,c)
    if t == "MultiPoint": return min(math.dist(p,q) for q in c)
    if t == "LineString": return line_distance(p,c)
    if t == "MultiLineString": return min(line_distance(p,line) for line in c)
    if t == "Polygon": return polygon_distance(p,c)
    if t == "MultiPolygon": return min(polygon_distance(p,poly) for poly in c)
    raise ValueError(f"Unknown geometry type: {t}")

def nearby(root, anchor, radius=None, limit=10, region=None, category=None, radius_km=None):
    if radius is not None and radius_km is not None:
        raise ValueError("Choose either radius or radius_km.")
    if radius is not None and (not math.isfinite(radius) or radius < 0):
        raise ValueError("Radius must be finite and nonnegative.")
    if limit < 1:
        raise ValueError("Limit must be positive.")
    full = search(root)
    scale=full["coordinate_system"].get("meters_per_unit")
    if radius_km is not None:
        if not scale or not math.isfinite(radius_km) or radius_km<0: raise ValueError("Kilometer radius requires approximate scale and nonnegative finite radius.")
        radius=radius_km*1000/scale
    if isinstance(anchor, str):
        needle = anchor.casefold().strip()
        matches = [f for f in full["results"] if any(needle == s.casefold() for s in [f["id"],f["name"],*f.get("aliases",[])])]
        exact_id=[f for f in matches if f["id"].casefold()==needle]
        if exact_id: matches=exact_id
        if len(matches) != 1:
            raise ValueError("Anchor name must match exactly one known place.")
        base = matches[0]
        if not base["geometry"] or base["geometry"]["type"] != "Point":
            raise ValueError("Anchor must be a point; use explicit coordinates for other geometries.")
        center, anchor_id = base["geometry"]["coordinates"], base["id"]
    else:
        center, anchor_id = anchor, None
        if len(center) != 2 or not all(math.isfinite(x) for x in center):
            raise ValueError("Anchor must contain two finite coordinates.")
    results = []
    for feature in full["results"]:
        if feature["id"] == anchor_id or region and feature["region"] != region or category and feature["category"] != category:
            continue
        distance = geometry_distance(center,feature["geometry"])
        if distance is not None and (radius is None or distance <= radius):
            result={**feature, "distance_reference_units": distance}
            if scale: result["distance_km_estimate"]=round(distance*scale/1000,3)
            results.append(result)
    results.sort(key=lambda f:(f["distance_reference_units"],f["id"]))
    return {**full, "anchor":{"id":anchor_id,"coordinates":center}, "radius_reference_units":radius, "results":results[:limit]}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("term", nargs="?", help="Name, ID, or alias")
    parser.add_argument("--region")
    parser.add_argument("--category")
    anchors = parser.add_mutually_exclusive_group()
    anchors.add_argument("--near", help="Exact name or ID of a known point")
    anchors.add_argument("--near-xy", nargs=2, type=float, metavar=("X","Y"))
    radii=parser.add_mutually_exclusive_group()
    radii.add_argument("--radius", type=float, help="Radius in reference coordinate units")
    radii.add_argument("--radius-km", type=float, help="Approximate radius in kilometers using printed map scale")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    try:
        anchor = args.near if args.near is not None else args.near_xy
        if anchor is not None:
            if args.term:
                parser.error("Use --category to filter nearby results, not a positional term.")
            result = nearby(ROOT, anchor, args.radius, args.limit, args.region, args.category, args.radius_km)
        else:
            if args.radius is not None or args.radius_km is not None:
                parser.error("--radius requires --near or --near-xy.")
            result = search(ROOT, args.term, args.region, args.category)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except ValueError as exc:
        parser.error(str(exc))
