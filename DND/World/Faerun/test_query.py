import unittest
from query import ROOT, search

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

if __name__ == "__main__":
    unittest.main()
