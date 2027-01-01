# Faerûn reference index

This folder is the agent-facing source of geographic reference information for the vault. The initial data consists only of two existing campaign-vault markers, not an independently surveyed or complete map. The campaign's own unnamed town is intentionally left in the existing Obsidian map and is not included here.

## Agent workflow

1. Read `manifest.json` first; load only the regions needed for a request.
2. Use feature IDs for relationships, and read the declared planar coordinate frame before interpreting any geometry.
3. Treat unverified locations and geometry as approximate. Do not invent missing information or present inferred details as documented lore.
4. Keep original game/world-generation decisions separate from established reference information.

## Coordinate calibration

The existing Obsidian Leaflet note is `DND/World/Sword-Coast/Sword Coast.md`. Its map bounds are 0–10200 horizontally and 0–6600 vertically. The initial feature coordinates are imported from the existing marker configuration: Leaflet [vertical, horizontal] becomes [x, y]. The reference frame is lower-left with +y up. Existing configured scale is 0.444 km/unit; it has not been independently calibrated and is not used as a verified distance conversion.

## Validation

The future overlay should read these same JSON records and render them relative to the user-provided reference image, not recreate the map artwork or store a second geographic dataset. Existing Obsidian notes and map markers remain untouched. Validate marker alignment and scale before expanding or exporting the dataset.

## Querying

Run from this directory:

```sh
python query.py Neverwinter
python query.py --region sword-coast --category settlement
python validate.py
```

The query returns only relevant JSON records, including the coordinate frame and current completeness status. It never loads an image.

## Generic tile tooling

`tile_pipeline.py` creates overlapping pixel crop plans and merges externally supplied point observations. It also reports potential connections between line endpoints for review. It does not interpret images, infer lore, or automatically connect ambiguous lines. Tile observations are in a top-left pixel frame; the vault reference uses a lower-left planar frame. A calibrated transform must be recorded before converting or merging those observations into canonical geographic data. Refer to the tool's `--help`.

For spatial queries:

```sh
python query.py --near Neverwinter --radius 500
python query.py --near-xy 4000 5000 --limit 5
```

Distances are straight-line distances to the recorded feature geometry, not travel distances. Radius and distance use reference coordinate units; a physical distance conversion must be verified before engine export.
