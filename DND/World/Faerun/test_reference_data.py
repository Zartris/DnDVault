import json
import tempfile
import shutil
import unittest
from pathlib import Path
from query import ROOT, search, nearby
from import_observations import main
from validate import validate

class ReferenceDataTests(unittest.TestCase):
    def test_labels_excluded_from_nearby(self):
        full=search(ROOT)
        label=next(f for f in full["results"] if "label_anchor" in f)
        self.assertIsNone(label["geometry"])
        result=nearby(ROOT,label["label_anchor"],limit=1000)
        self.assertNotIn(label["id"],[f["id"] for f in result["results"]])
    def test_seed_note_unchanged(self):
        result=search(ROOT,"Neverwinter")
        self.assertEqual(len(result["results"]),1)
        self.assertEqual(result["results"][0]["note_path"],"DND/World/Sword-Coast/Towns/Neverwinter.md")
    def test_rebuild_stable(self):
        with tempfile.TemporaryDirectory() as work:
            scratch=Path(work)/"data"
            shutil.copytree(ROOT,scratch,ignore=shutil.ignore_patterns("__pycache__","overlay.html"))
            before=search(scratch)
            main(scratch)
            self.assertEqual(before,search(scratch))
            self.assertEqual(validate(scratch),[])
if __name__=="__main__":unittest.main()
