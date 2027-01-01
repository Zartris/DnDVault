import json
import unittest

from tile_pipeline import flag_line_endpoints, merge_points, plan_tiles


def point(name, tile, xy, label="Crossroads", kind="landmark"):
    return {"observation_id": name, "tile_id": tile, "kind": kind, "label": label, "xy": xy}


def line(name, tile, points, label="River", kind="river"):
    return {"segment_id": name, "tile_id": tile, "kind": kind, "label": label, "points": points}


class PlanTests(unittest.TestCase):
    def test_exact_pixel_coverage_and_no_tiny_tail(self):
        plan = plan_tiles(11, 9, 6, 5, 2)
        covered = set()
        for tile in plan["tiles"]:
            l, t, r, b = tile["bounds"]
            self.assertEqual((r - l, b - t), (6, 5))
            self.assertGreaterEqual(l, 0)
            self.assertGreaterEqual(t, 0)
            self.assertLessEqual(r, 11)
            self.assertLessEqual(b, 9)
            covered.update((x, y) for x in range(l, r) for y in range(t, b))
        self.assertEqual(covered, {(x, y) for x in range(11) for y in range(9)})

    def test_small_image(self):
        self.assertEqual(plan_tiles(3, 5, 6, 8, 2)["tiles"][0]["bounds"], [0, 0, 3, 5])

    def test_invalid_args(self):
        for args in [(0,1,1,1,0), (1,1,1,1,1), (2,1,1,1,-1), (2,1,True,1,0)]:
            with self.assertRaises(ValueError):
                plan_tiles(*args)


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.plan = plan_tiles(180, 100, 100, 100, 20)
        self.left = "r000c000"
        self.right = "r000c001"

    def test_merge_normalizes_labels_and_global_coordinates(self):
        out = merge_points(self.plan, [
            point("b", self.right, [10, 40], " crossroads "),
            point("a", self.left, [91, 40]),
        ], 2)
        self.assertEqual(len(out["points"]), 1)
        self.assertEqual(out["points"][0]["global_xy"], [90.5, 40])
        self.assertEqual(out["points"][0]["observation_ids"], ["a", "b"])
        self.assertEqual(out["warnings"], [])
        json.dumps(out, allow_nan=False)

    def test_differing_label_or_kind_never_merges(self):
        out = merge_points(self.plan, [
            point("a", self.left, [90, 40]),
            point("b", self.right, [10, 40], "Crossroads", "settlement"),
            point("c", self.right, [10, 40], "Other"),
        ], 2)
        self.assertEqual(len(out["points"]), 3)

    def test_multiple_candidates_are_preserved(self):
        out = merge_points(self.plan, [
            point("a", self.left, [90, 40]),
            point("b", self.right, [10, 40]),
            point("c", self.right, [11, 40]),
        ], 2)
        self.assertEqual(len(out["points"]), 3)
        self.assertEqual(out["warnings"][0]["observation_ids"], ["a", "b", "c"])

    def test_transitive_only_group_preserved(self):
        plan = plan_tiles(200, 100, 130, 100, 100 - 1)
        # tiles start at 0, 31, 62, 70. All three cover x=96..100.
        out = merge_points(plan, [
            point("a", "r000c000", [96, 40]),
            point("b", "r000c001", [67, 40]),
            point("c", "r000c002", [38, 40]),
        ], 2)
        self.assertEqual(len(out["points"]), 3)
        self.assertEqual(len(out["warnings"]), 1)

    def test_invalid_coordinates_and_duplicate_ids_rejected(self):
        with self.assertRaises(ValueError):
            merge_points(self.plan, [point("a", self.left, [101, 2])], 2)
        with self.assertRaises(ValueError):
            merge_points(self.plan, [point("a", self.left, [1, 2]), point("a", self.right, [1, 2])], 2)

    def test_unlabeled_points_not_merged(self):
        out = merge_points(self.plan, [
            point("a", self.left, [90, 40], ""),
            point("b", self.right, [10, 40], ""),
        ], 2)
        self.assertEqual(len(out["points"]), 2)

    def test_line_audit_ambiguous_and_non_mutual(self):
        out = flag_line_endpoints(self.plan, [
            line("a", self.left, [[10, 20], [99, 20]]),
            line("b", self.right, [[19, 20], [90, 20]]),
            line("c", self.right, [[20, 20], [90, 25]]),
        ], 2, 20)
        audit = {(e["segment_id"],e["end"]):e for e in out["endpoint_audit"]}
        self.assertEqual(audit["a","end"]["status"], "multiple_candidates")
        self.assertEqual(len(audit["a","end"]["candidates"]), 2)
        self.assertEqual(audit["b","start"]["status"], "non_mutual")

    def test_single_candidate_and_unmatched(self):
        out = flag_line_endpoints(self.plan, [
            line("a", self.left, [[10, 20], [99, 20]]),
            line("single", self.right, [[19, 20], [99, 20]]),
            line("other", self.left, [[10, 80], [99, 80]], "Other"),
        ], 2)
        audit = {(e["segment_id"],e["end"]):e for e in out["endpoint_audit"]}
        self.assertEqual(audit["a","end"]["status"], "candidate")
        self.assertEqual(audit["other","end"]["status"], "unmatched")
        self.assertNotIn(("single","end"), audit)


if __name__ == "__main__":
    unittest.main()
