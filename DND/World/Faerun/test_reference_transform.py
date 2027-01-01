import unittest
from reference_transform import to_reference, to_image
class TransformTests(unittest.TestCase):
    def test_corners(self):
        self.assertEqual(to_reference([0,0],[3600,2329],[10200,6600]),[0,6600])
        self.assertEqual(to_reference([3600,2329],[3600,2329],[10200,6600]),[10200,0])
    def test_roundtrip(self):
        p=[1435.1,479.7]
        q=to_image(to_reference(p,[3600,2329],[10200,6600]),[3600,2329],[10200,6600])
        for a,b in zip(p,q): self.assertAlmostEqual(a,b)
    def test_outside(self):
        with self.assertRaises(ValueError): to_reference([3601,10],[3600,2329],[10200,6600])
if __name__ == "__main__": unittest.main()
