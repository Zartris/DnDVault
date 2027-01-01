# Faerûn geographic reference index

This is the agent-facing JSON backend for the vault. The current first-pass index contains 115 records: 66 approximate point locations (including two existing vault pins) and 49 printed-label anchors. It is **incomplete**: not every map label is captured, and roads, rivers and terrain polygons are not mapped. Lore enrichment and definitive classifications remain future work.

The campaign's own unnamed town stays in the existing Obsidian map and is not included here.

## Agent workflow

1. Read `manifest.json` first; load only the regional JSON files needed for a request. Reference partitions are extraction groupings, not canonical region boundaries.
2. Use feature IDs for relationships and the coordinate frame for geometry. `label_anchor` is a printed label reference only, never a physical location or centroid; it is excluded from distance queries.
3. Treat unverified locations and geometry as approximate. Do not invent missing information or present inferred details as documented lore.
4. Keep original game/world-generation decisions separate from established reference information.

## Query

Run from this directory:

```sh
python query.py Neverwinter
python query.py --near Neverwinter --radius-km 200
python query.py --near-xy 4000 5000 --limit 5
python query.py --region sword-coast --category settlement
python validate.py
```

Distances are straight-line distances to recorded feature geometry, not travel distances. Physical distances are scale-based estimates. All query results report the dataset status and coordinate system. Queries never read images.

## Reference frame and evidence

The existing Obsidian Leaflet note is `DND/World/Sword-Coast/Sword Coast.md`. Its bounds and the native medium map dimensions both match 10200 × 6600. The backend uses lower-left origin, +x right and +y up. The verified source files are already in `DND/images/Maps/`; no map pixels are duplicated here.

The printed medium-map scale bar is 500 miles over 1815.5 native pixels. This yields about 443.223 m/reference unit with practical scale uncertainty ±4 m/unit. Cartographic distance accuracy beyond the bar has not been independently established.

Neverwinter's existing pin closely agrees with its observed marker (about 2 low-resolution pixels). Phandalin's existing pin is preserved, but no matching symbol/label was found in the targeted crops. Two crowded labels (Gauntlgrym and Mount Hotenow) were refined from native medium-resolution crops. The observations cache preserves visual estimates, source frames and confidence without requiring repeated image analysis.

## Human validation

Open the generated `overlay.html` in a browser from your local vault checkout. It displays the existing medium-resolution map with clickable point markers and distinct amber printed-label anchors, searchable names and linked Markdown note paths. Regenerate it after data changes:

```sh
python generate_overlay.py
```

This is a simple standalone validation view, not an Obsidian plugin. It does not modify existing maps, notes or plugin configuration. The backend data remains the source of truth; the overlay is a generated snapshot.

## Markdown integration

Features may have a vault-relative `note_path`. Neverwinter and Phandalin link to their existing notes. The validator can check actual linked files:

```sh
python validate.py --vault-root ../../..
```

A future Obsidian plugin can create Markdown notes, organize custom towns and environment information, link notes to features, and maintain backend records without manual JSON editing. No plugin is implemented here.

## Rebuild and tests

```sh
python import_observations.py
python validate.py
python generate_overlay.py
python -m unittest discover -p 'test_*.py'
```

The importer merges cached approximate named-feature observations, preserves existing vault markers, refines matching points using medium-resolution observations, and withholds conflicting placements. The generic `tile_pipeline.py` tool plans overlapping crop coordinates and conservatively merges sample observations. It flags ambiguous cross-tile line endpoints rather than automatically joining them; it does not interpret images or supply an official road network.

The reference index is suitable for querying approximate known locations. It does not reproduce the official map artwork, exact terrain geometry, or an existing game level.
