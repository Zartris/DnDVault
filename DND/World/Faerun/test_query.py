import unittest
from query import ROOT, search, nearby, geometry_distance

class QueryTests(unittest.TestCase):
    def test_existing_place(self):
        result = search(ROOT, "NEVERWINTER")
        self.assertEqual([x["id"] for x in result["results"]], ["neverwinter"])
        self.assertEqual(result["dataset_status"], "incomplete")

    def test_filter(self):
        result = search(ROOT, region="sword-coast", category="settlement")
        self.assertEqual({x["id"] for x in result["results"]}, {"neverwinter", "phandalin"})

    def test_unknown(self):
        self.assertEqual(search(ROOT, "no-such-location")["results"], [])

    def test_nearby(self):
        r = nearby(ROOT, "Neverwinter", region="sword-coast")
        self.assertEqual(r["results"][0]["id"], "phandalin")
        self.assertAlmostEqual(r["results"][0]["distance_reference_units"], 412.93, delta=0.1)
        self.assertEqual(nearby(ROOT, "Neverwinter", radius=400, region="sword-coast")["results"], [])
        self.assertEqual(len(nearby(ROOT, "Neverwinter", radius=500, region="sword-coast")["results"]),1)

    def test_km_query(self):
        r=nearby(ROOT,"Neverwinter",radius_km=200,region="sword-coast")
        self.assertEqual(r["results"][0]["id"],"phandalin")
        self.assertAlmostEqual(r["results"][0]["distance_km_estimate"],183.023,delta=0.1)

    def test_geometry_distance(self):
        line={"type":"LineString","coordinates":[[0,0],[4,0]]}
        self.assertEqual(geometry_distance([2,3],line),3)
        polygon={"type":"Polygon","coordinates":[[[0,0],[10,0],[10,10],[0,10],[0,0]],[[4,4],[6,4],[6,6],[4,6],[4,4]]]}
        self.assertEqual(geometry_distance([2,2],polygon),0)
        self.assertEqual(geometry_distance([5,5],polygon),1)
        self.assertEqual(geometry_distance([12,5],polygon),2)

    def test_unknown_anchor(self):
        with self.assertRaises(ValueError):
            nearby(ROOT,"not-a-place")

if __name__ == "__main__":
    unittest.main()
