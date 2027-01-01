#!/usr/bin/env python3
"""Validate the reference JSON data, using only the Python standard library."""
import argparse
import json
import math
import re
import sys
from pathlib import Path


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def _bad_constant(value):
    raise ValueError(f"invalid numeric constant {value}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_pairs, parse_constant=_bad_constant)


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _type_matches(value, kind):
    return {
        "null": lambda: value is None,
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "integer": lambda: _number(value) and int(value) == value,
        "number": lambda: _number(value),
        "boolean": lambda: isinstance(value, bool),
    }[kind]()


def shape_errors(value, spec, root, path="$"):
    """Evaluate the JSON Schema subset used by this dataset's schema."""
    errors = []
    if "$ref" in spec:
        target = root
        for key in spec["$ref"].removeprefix("#/").split("/"):
            target = target[key]
        return shape_errors(value, target, root, path)
    if "oneOf" in spec:
        alternatives = [shape_errors(value, option, root, path) for option in spec["oneOf"]]
        matches = sum(not problems for problems in alternatives)
        if matches != 1:
            errors.append(f"{path}: expected exactly one matching alternative, found {matches}")
            if not matches:
                errors.extend(min(alternatives, key=len))
        return errors
    if "type" in spec:
        kinds = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
        if not any(_type_matches(value, kind) for kind in kinds):
            return [f"{path}: expected {' or '.join(kinds)}"]
    if "const" in spec and value != spec["const"]:
        errors.append(f"{path}: expected {spec['const']!r}")
    if "enum" in spec and value not in spec["enum"]:
        errors.append(f"{path}: unexpected value {value!r}")
    if isinstance(value, dict):
        properties = spec.get("properties", {})
        for key in spec.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        if spec.get("additionalProperties") is False:
            for key in value.keys() - properties.keys():
                errors.append(f"{path}: unknown key {key!r}")
        for key, subspec in properties.items():
            if key in value:
                errors.extend(shape_errors(value[key], subspec, root, f"{path}.{key}"))
    if isinstance(value, list):
        if len(value) < spec.get("minItems", 0):
            errors.append(f"{path}: too few items")
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            errors.append(f"{path}: too many items")
        if spec.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in value}) != len(value):
            errors.append(f"{path}: duplicate items")
        if "items" in spec:
            for i, item in enumerate(value):
                errors.extend(shape_errors(item, spec["items"], root, f"{path}[{i}]"))
    if isinstance(value, str):
        if len(value) < spec.get("minLength", 0):
            errors.append(f"{path}: too short")
        if "pattern" in spec and not re.search(spec["pattern"], value):
            errors.append(f"{path}: invalid format {value!r}")
    if _number(value):
        if "minimum" in spec and value < spec["minimum"]:
            errors.append(f"{path}: below minimum")
        if "maximum" in spec and value > spec["maximum"]:
            errors.append(f"{path}: above maximum")
        if "exclusiveMinimum" in spec and value <= spec["exclusiveMinimum"]:
            errors.append(f"{path}: must exceed minimum")
    return errors


def _points(geometry):
    coordinates = geometry["coordinates"]
    kind = geometry["type"]
    if kind == "Point":
        return [coordinates]
    if kind in {"MultiPoint", "LineString"}:
        return coordinates
    if kind in {"Polygon", "MultiLineString"}:
        return [point for sequence in coordinates for point in sequence]
    return [point for polygon in coordinates for ring in polygon for point in ring]


def _rings(geometry):
    if geometry["type"] == "Polygon":
        return geometry["coordinates"]
    if geometry["type"] == "MultiPolygon":
        return [ring for polygon in geometry["coordinates"] for ring in polygon]
    return []


def _bbox_inside(inner, outer):
    return outer[0] <= inner[0] <= inner[2] <= outer[2] and outer[1] <= inner[1] <= inner[3] <= outer[3]


def validate(root_dir, vault_root=None):
    root = Path(root_dir).resolve()
    vault = Path(vault_root).resolve() if vault_root is not None else None
    errors = []
    if vault is not None and not vault.is_dir():
        return [f"vault root is not a directory: {vault}"]
    try:
        schema = read_json(root / "schema.json")
        manifest = read_json(root / "manifest.json")
    except (OSError, ValueError) as exc:
        return [str(exc)]
    errors.extend(shape_errors(manifest, schema["$defs"]["manifest"], schema, "manifest"))
    if errors:
        return errors

    frame = manifest["coordinate_system"]
    width, height = frame["width"], frame["height"]
    expected_axes = {"top_left": "+x_right,+y_down", "lower_left": "+x_right,+y_up"}
    if frame["axes"] != expected_axes[frame["origin"]]:
        errors.append("manifest: origin and axes are inconsistent")
    if (width is None) != (height is None):
        errors.append("manifest: both frame extents must be known, or both unknown")
    if frame["extent_basis"] == "unknown" and width is not None:
        errors.append("manifest: unknown extent basis conflicts with declared extents")
    if frame["extent_basis"] != "unknown" and width is None:
        errors.append("manifest: extent basis requires extents")
    frame_bbox = (0, 0, width, height) if width is not None and height is not None else None

    def bbox_ok(bbox, path):
        if bbox is None:
            return False
        if bbox[0] > bbox[2] or bbox[1] > bbox[3]:
            errors.append(f"{path}: reversed bbox")
            return False
        if frame_bbox is None:
            errors.append(f"{path}: known geometry requires known frame extents")
            return False
        if not _bbox_inside(bbox, frame_bbox):
            errors.append(f"{path}: bbox outside reference frame")
            return False
        return True

    source_ids = set()
    for item in manifest["sources"]:
        if item["id"] in source_ids:
            errors.append(f"duplicate source ID {item['id']}")
        source_ids.add(item["id"])

    region_ids, region_paths = set(), set()
    feature_ids, relations = set(), []
    if manifest["status"] == "complete" and not manifest["regions"]:
        errors.append("manifest: complete dataset must declare regions")
    for entry in manifest["regions"]:
        region_id, region_path = entry["id"], entry["path"]
        if region_id in region_ids:
            errors.append(f"duplicate region ID {region_id}")
        region_ids.add(region_id)
        if region_path in region_paths:
            errors.append(f"duplicate region path {region_path}")
        region_paths.add(region_path)
        if entry["bbox"] is not None:
            bbox_ok(entry["bbox"], region_id)
        path = (root / region_path).resolve()
        if root not in path.parents:
            errors.append(f"{region_id}: region path escapes dataset")
            continue
        try:
            region = read_json(path)
        except (OSError, ValueError) as exc:
            errors.append(f"{region_id}: {exc}")
            continue
        region_errors = shape_errors(region, schema["$defs"]["region"], schema, region_id)
        if region_errors:
            errors.extend(region_errors)
            continue
        if region["id"] != region_id:
            errors.append(f"{region_path}: region ID mismatch")
        if manifest["status"] == "complete" and region["status"] != "complete":
            errors.append(f"{region_id}: complete manifest contains incomplete region")
        if region["status"] == "complete" and entry["bbox"] is None:
            errors.append(f"{region_id}: complete region needs bbox")
        for feature in region["features"]:
            fid = feature["id"]
            here = f"{region_id}/{fid}"
            if fid in feature_ids:
                errors.append(f"{here}: duplicate feature ID")
            feature_ids.add(fid)
            if vault is not None and "note_path" in feature:
                note_path = (vault / feature["note_path"]).resolve()
                if vault not in note_path.parents:
                    errors.append(f"{here}: note_path escapes vault root")
                elif not note_path.is_file():
                    errors.append(f"{here}: note_path does not identify an existing file")
            if region["status"] == "complete" and feature["status"] != "complete":
                errors.append(f"{here}: complete region contains incomplete feature")
            provenance = feature["provenance"]
            for source_id in provenance["source_ids"]:
                if source_id not in source_ids:
                    errors.append(f"{here}: unknown source {source_id}")
            if provenance["method"] in {"observed", "documented"} and not provenance["source_ids"]:
                errors.append(f"{here}: source-based provenance needs a source")
            if feature["status"] == "complete" and (feature["geometry"] is None or provenance["method"] == "unknown"):
                errors.append(f"{here}: complete feature requires geometry and known provenance")
            for relation in feature.get("relations", []):
                relations.append((here, relation["target"]))
            geometry = feature["geometry"]
            if "label_anchor" in feature:
                lx,ly=feature["label_anchor"]
                bbox_ok([lx,ly,lx,ly],here+" label_anchor")
            declared = feature.get("bbox")
            if declared is not None:
                bbox_ok(declared, here)
            if geometry is None:
                if declared is not None:
                    errors.append(f"{here}: bbox without geometry")
                continue
            points = _points(geometry)
            true_box = [min(p[0] for p in points), min(p[1] for p in points),
                        max(p[0] for p in points), max(p[1] for p in points)]
            bbox_ok(true_box, here)
            if declared is not None and not _bbox_inside(true_box, declared):
                errors.append(f"{here}: geometry outside feature bbox")
            if entry["bbox"] is None:
                errors.append(f"{here}: mapped feature requires region bbox")
            elif not _bbox_inside(true_box, entry["bbox"]):
                errors.append(f"{here}: geometry outside region bbox")
            for ring in _rings(geometry):
                if ring[0] != ring[-1]:
                    errors.append(f"{here}: polygon ring is not closed")
                elif len({tuple(p) for p in ring[:-1]}) < 3:
                    errors.append(f"{here}: polygon ring has fewer than three distinct vertices")
    for here, target in relations:
        if target not in feature_ids and target not in region_ids:
            errors.append(f"{here}: unknown relationship target {target}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).parent)
    parser.add_argument("--vault-root", type=Path, help="Optionally check that linked notes exist within this vault")
    args = parser.parse_args()
    errors = validate(args.root, vault_root=args.vault_root)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Valid dataset structure; completeness and geographic accuracy are not certified.")
    if args.vault_root is None:
        print("Linked note paths checked for syntax only (supply --vault-root to verify existence).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
