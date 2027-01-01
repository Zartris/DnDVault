"""Synthetic fixture tests for validate.py. No official map geometry is included."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from validate import validate

HERE = Path(__file__).parent


def feature(fid, geometry):
    return {
        "id": fid, "name": fid, "category": "landmark", "status": "incomplete",
        "geometry": geometry,
        "provenance": {"method": "original", "source_ids": [], "confidence": None},
    }


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "regions").mkdir()
        shutil.copyfile(HERE / "schema.json", self.root / "schema.json")
        self.manifest = {
            "schema_version": "1.0", "kind": "manifest",
            "id": "synthetic", "status": "incomplete",
            "coordinate_system": {
                "type": "reference_plane", "origin": "lower_left",
                "axes": "+x_right,+y_up", "width": 100, "height": 80,
                "extent_basis": "declared_bounds", "meters_per_unit": None,
            },
            "sources": [{"id": "example", "description": "Original synthetic fixture"}],
            "regions": [{"id": "test", "path": "regions/test.json", "bbox": [0, 0, 100, 80]}],
        }
        ring = [[1, 1], [1, 2], [2, 1], [1, 1]]
        self.region = {
            "schema_version": "1.0", "kind": "region", "id": "test",
            "status": "incomplete", "features": [
                feature("a", {"type": "Point", "coordinates": [12, 14]}),
                feature("b", {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}),
                feature("c", {"type": "Polygon", "coordinates": [ring]}),
                feature("d", {"type": "MultiPoint", "coordinates": [[1, 1], [2, 2]]}),
                feature("e", {"type": "MultiLineString", "coordinates": [[[1, 1], [2, 2]]]}),
                feature("f", {"type": "MultiPolygon", "coordinates": [[ring]]}),
                feature("g", None),
            ],
        }
        self.region["features"][0]["relations"] = [{"type": "near", "target": "b"}]

    def run_validation(self, vault_root=None):
        for path, obj in (
            (self.root / "manifest.json", self.manifest),
            (self.root / "regions/test.json", self.region),
        ):
            path.write_text(json.dumps(obj), encoding="utf-8")
        return validate(self.root, vault_root=vault_root)

    def assert_invalid(self, phrase):
        errors = self.run_validation()
        self.assertTrue(any(phrase in err for err in errors), errors)

    def test_valid_all_geometry_types(self):
        self.assertEqual(self.run_validation(), [])

    def test_reference_frame_orientation(self):
        self.manifest["coordinate_system"]["origin"] = "top_left"
        self.assert_invalid("origin and axes")

    def test_outside_frame(self):
        self.region["features"][0]["geometry"]["coordinates"] = [101, 15]
        self.assert_invalid("outside reference frame")

    def test_missing_region_bbox(self):
        self.manifest["regions"][0]["bbox"] = None
        self.assert_invalid("requires region bbox")

    def test_polygon_ring_not_closed(self):
        self.region["features"][2]["geometry"]["coordinates"][0][-1] = [3, 3]
        self.assert_invalid("not closed")

    def test_duplicate_feature(self):
        self.region["features"].append(copy.deepcopy(self.region["features"][0]))
        self.assert_invalid("duplicate feature ID")

    def test_unknown_relationship(self):
        self.region["features"][0]["relations"][0]["target"] = "missing"
        self.assert_invalid("unknown relationship target")

    def test_unknown_source(self):
        self.region["features"][0]["provenance"]["source_ids"] = ["missing"]
        self.assert_invalid("unknown source")

    def test_incomplete_feature_cannot_be_complete(self):
        self.region["features"][-1]["status"] = "complete"
        self.assert_invalid("requires geometry")

    def test_bool_is_not_coordinate(self):
        self.region["features"][0]["geometry"]["coordinates"] = [True, 1]
        self.assertTrue(self.run_validation())

    def test_manifest_empty_incomplete(self):
        self.manifest["regions"] = []
        self.assertEqual(self.run_validation(), [])

    def test_manifest_empty_complete(self):
        self.manifest["regions"] = []
        self.manifest["status"] = "complete"
        self.assert_invalid("must declare regions")

    def test_vault_relative_note_paths(self):
        for note_path in ["Locations/Old town.md", "Root note.md", "Ældre noter/By.md"]:
            with self.subTest(note_path=note_path):
                self.region["features"][0]["note_path"] = note_path
                self.assertEqual(self.run_validation(), [])

    def test_unsafe_note_paths(self):
        for note_path in ["/absolute.md", "../outside.md", "./note.md",
                          "nested/../outside.md", "nested/./note.md",
                          "nested//note.md", r"C:\note.md", "C:note.md",
                          "note.json", "note.md\n", "note.md\x00"]:
            with self.subTest(note_path=note_path):
                self.region["features"][0]["note_path"] = note_path
                self.assert_invalid("note_path")

    def test_vault_root_existing_note(self):
        vault = self.root / "vault"
        (vault / "Locations").mkdir(parents=True)
        (vault / "Locations/Old town.md").write_text("# A note", encoding="utf-8")
        self.region["features"][0]["note_path"] = "Locations/Old town.md"
        self.assertEqual(self.run_validation(vault_root=vault), [])

    def test_vault_root_missing_note(self):
        vault = self.root / "vault"
        vault.mkdir()
        self.region["features"][0]["note_path"] = "Locations/Missing.md"
        errors = self.run_validation(vault_root=vault)
        self.assertTrue(any("note_path does not identify an existing file" in err for err in errors), errors)

    def test_vault_root_escape_via_symlink(self):
        vault = self.root / "vault"
        vault.mkdir()
        outside = self.root / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        (vault / "linked.md").symlink_to(outside)
        self.region["features"][0]["note_path"] = "linked.md"
        errors = self.run_validation(vault_root=vault)
        self.assertTrue(any("note_path escapes vault root" in err for err in errors), errors)

    def test_future_unknown_coordinate_extent(self):
        self.manifest["regions"] = []
        frame = self.manifest["coordinate_system"]
        frame["width"] = frame["height"] = None
        frame["extent_basis"] = "unknown"
        self.assertEqual(self.run_validation(), [])


if __name__ == "__main__":
    unittest.main()
