"""Read-only, image-free queries over the regional reference JSON."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def search(root, term=None, region=None, category=None):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    needle = term.casefold().strip() if term else None
    results = []
    for entry in manifest["regions"]:
        if region and entry["id"] != region:
            continue
        data = json.loads((root / entry["path"]).read_text(encoding="utf-8"))
        for feature in data["features"]:
            if category and feature["category"] != category:
                continue
            terms = [feature["id"], feature["name"], *feature.get("aliases", [])]
            if needle and not any(needle in text.casefold() for text in terms):
                continue
            results.append({"region": entry["id"], **feature})
    return {"dataset_status": manifest["status"], "coordinate_system": manifest["coordinate_system"], "results": results}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("term", nargs="?", help="Name, ID, or alias")
    parser.add_argument("--region")
    parser.add_argument("--category")
    arguments = parser.parse_args()
    print(json.dumps(search(ROOT, arguments.term, arguments.region, arguments.category), indent=2, ensure_ascii=False))
