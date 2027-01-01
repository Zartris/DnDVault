# Faerûn geographic knowledge graph

This is the image-free JSON backend for the vault, derived from the existing repository map. The complete **10,200 × 6,600 source frame** has been reviewed in 20 overlapping native-resolution tiles, in two parallel visual passes. It is not a single-tile prototype.

## Deliverables

| File | Purpose |
|---|---|
| `manifest.json` | Coordinate frame, scale, sources and partition index |
| `regions/*.json` | 216 named features, retaining prior IDs and existing Markdown links |
| `knowledge-graph.json` | Generated graph: named features, approximate road junctions, relationships, and observed geometry |
| `observations/full-map/terrain-grid.json` | Entire-frame coarse cartographic terrain evidence and implicit four-neighbor grid |
| `observations/full-map/` | Cached overlapping tile observations, geometry observations, plan, reconciliation and road corridor estimates |
| `overlay.html` | Standalone interactive map/graph verification overlay |

### Extraction results

- **20/20 tiles**, 302 named-feature observations, 216 distinct named features after reconciliation: 66 physical point records and 150 printed-label anchors. The two existing manually authored vault pins remain unchanged; 63 other locations were refined using native-resolution symbol observations.
- 41 approximate road-network nodes and 40 visible corridor segments, including unnamed corridors where the map shows a road without identifying its name.
- 8 generalized **partial** named river traces and 82 coarse observed area envelopes, representing 81 named terrain/island features. Ten overlapping geometry observations were reconciled rather than shown twice.
- 108 graph edges: visible road corridors, observed road/river relationships, island placement, and explicitly mathematical proximity relationships.
- 6,732 terrain cells (6,076 inside the cartographic frame), each 100 native map units across, with 4-neighbor spatial adjacency, color-signature categories and uncertainty.

Full-frame review does **not** make the data authoritative: the original map does not draw all political/terrain boundaries or identify all waterways, and some printed labels or branches are ambiguous. A printed-label anchor is not a physical location or centroid. The graph records independently supported rough envelope/river observations without promoting text locations to physical positions. Envelopes are rectangular search bounds, not actual geographic polygons; river paths are partial; schematic road segments may deviate from the drawn centerline and must not be used as verified traversable routes. The terrain grid describes map-color evidence and may misclassify mixed cells; it is not an authoritative land-cover or passability survey. `status` remains `incomplete` to prevent false certainty. The raw tile review notes and withheld geometry are retained for further verification. No lore is invented or imported from external sources.

## Open the overlay

Open `DND/World/Faerun/overlay.html` locally in a browser from your vault checkout. It displays the original medium-resolution repository map and lets you search/select features, toggle physical points, printed-label anchors, road corridors, river traces, area envelopes, terrain evidence, and tile coverage. Zoom to native resolution to inspect alignment. Existing vault pins are distinguished from observed symbols. The image itself is not copied into the graph or modified.

## Query the graph without the map image

Run from this directory:

```sh
python query.py Neverwinter
python query.py --near Neverwinter --radius-km 200
python query.py --near-xy 4000 5000 --limit 5
python query.py --region sword-coast --category settlement
python query_graph.py --summary
python query_graph.py --node Neverwinter
python query_graph.py --node 'The High Forest'
python query_graph.py --terrain 5500 5000
python query_graph.py --geometry-near 5500 5000
python query_graph.py --road-path road-node-luskan-junction road-node-dragonspear-junction
```

`query.py` prioritizes exact names/IDs before substring results. Its distance queries use physical geometry only (not text anchors). `query_graph.py` exposes approximate visual envelopes/river traces separately, with evidence and warnings. Road-path queries return only connected schematic corridors (fewest graph edges, not shortest travel time). Distances are scale-based estimates, not travel distances. Graph edges specify relationship type and confidence; the grid's 4-neighbor adjacency is spatial, not navigability. Keep original campaign world-generation decisions separate from established reference information.

## Rebuild and validate

The normal rebuild uses cached observations and requires only Python's standard library. Read image tiles at discovery time only; overlapping native pixel crops share at least **450 pixels**. All tile bounds and raw observations are in `observations/full-map/`. Keep label anchors separate from physical symbols. Future extraction workers can operate on independent batches and merge the cache without rereading the whole image.

```sh
python import_observations.py
python build_graph.py
python generate_overlay.py
python validate.py --vault-root ../../..
python -m unittest discover -p 'test_*.py'
```

Optional: `python terrain_grid.py` regenerates the cached semantic grid from the verified original map using Pillow and NumPy. `python render_preview.py /path/to/preview.png` renders a static verification view (Pillow required). Avoid saving a second copy of the map artwork inside the repository.

## Coordinate frame and existing notes

The existing Obsidian Leaflet note is `DND/World/Sword-Coast/Sword Coast.md`. The reference frame uses lower-left origin, +x right and +y up. Native raster observations use top-left origin and are transformed consistently. The 500-mile printed scale bar measures roughly 1815.5 native pixels, corresponding to 443.223 m/reference unit (estimated practical scale uncertainty ±4 m/unit). Cartographic accuracy beyond the printed bar is not independently established.

Neverwinter and Phandalin retain the original vault coordinates and link to their existing notes. Neverwinter's mapped symbol agrees closely; Phandalin was not found as a matching printed symbol and remains an authored pin. The campaign's custom town and existing Obsidian notes/plugin configuration are untouched. Optional `note_path` fields link additional world notes without storing the note body in the graph.
