"""Rebuild approximate reference points from cached, user-map observation metadata."""
import json
import re
import unicodedata
from pathlib import Path
from reference_transform import to_reference

ROOT = Path(__file__).resolve().parent
SOURCES = ("northwest", "northwest-islands", "east", "southwest", "medium-checks", "west-medium-additions", "east-medium-additions", "sw-medium-additions")
SOURCE_ID = "vault-lowres-map"
def slug(text):
    text = unicodedata.normalize("NFKD", text.replace("\u2019", "'").replace("'", "")).encode("ascii","ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def main(root=ROOT):
    manifest = read(root/"manifest.json")
    extent = [manifest["coordinate_system"]["width"],manifest["coordinate_system"]["height"]]
    
    seed = read(root/"regions/sword-coast.json")
    known={slug(f["name"]):f for f in seed["features"]}
    collected={}
    conflicts=[]
    skipped=[]
    for group in SOURCES:
        rel=f"observations/{group}.json"
        if not (root/rel).is_file(): continue
        data=read(root/rel)
        medium="medium" in group
        image_size=[10200,6600] if medium else [3600,2329]
        source_id="vault-medium-map" if medium else SOURCE_ID
        records=data if isinstance(data,list) else data["observations"]
        for i,rec in enumerate(records):
            name=rec["name"]
            category=rec.get("category",rec.get("kind","named_point")).replace("_","-")
            anchor_type=rec.get("anchor_kind") or rec.get("position_type") or rec.get("anchor_type") or "physical_symbol_center"
            is_label="label" in anchor_type or "text" in anchor_type
            is_area_label=is_label and (category.endswith("-label") or category in ("island","region","water-body","forest","road","river","mountain-range","coastal-region"))
            key=slug(name)+("-area" if is_area_label else "")
            at=rec.get("pixel_xy")
            evidence=f"{rel}#/observations/{i}" if not isinstance(data,list) else f"{rel}#/{i}"
            if key in known:
                skipped.append({"name":name,"reason":"existing vault marker preserved","observation":evidence})
                continue
            if at is None:
                skipped.append({"name":name,"reason":"no observed anchor","observation":evidence})
                continue
            ref=to_reference(at,image_size,extent)
            item={"name":name,"category":category,"at":at,"ref":ref,"medium":medium,"label":is_label,"group":group,"evidence":[evidence],"source_ids":[source_id],"observation":rec}
            if key in collected:
                previous=collected[key]
                from math import dist
                if item["label"] != previous["label"]:
                    previous["evidence"].append(evidence)
                    if source_id not in previous["source_ids"]: previous["source_ids"].append(source_id)
                    if previous["label"]:
                        previous.update({k:item[k] for k in ("at","ref","medium","observation","label","category")})
                    continue
                if dist(ref,previous["ref"])>45:
                    conflicts.append({"name":name,"observations":previous["evidence"]+[evidence],"reason":"same-name anchors differ by >45 reference units; withheld from import"})
                    previous["conflict"]=True
                    continue
                previous["evidence"].append(evidence)
                if source_id not in previous["source_ids"]: previous["source_ids"].append(source_id)
                if medium and not previous["medium"]:
                    previous.update({k:item[k] for k in ("at","ref","medium","observation")})
                # Retain more detailed category if another crop provided one.
                if previous["category"] in ("named-point","named-site") and category not in ("named-point","named-site"):
                    previous["category"]=category
                continue
            collected[key]=item
    entries=[entry for entry in manifest["regions"] if not entry["id"].startswith("reference-")]
    counts={}
    for group in SOURCES:
        features=[]
        for key,item in collected.items():
            if item["group"]!=group or item.get("conflict"):
                continue
            rec=item["observation"]
            at=item["at"]
            kind=item["category"]
            feature={
              "id":key,"name":item["name"],"category":kind,
              "status":"incomplete",
              "geometry":None if item["label"] else {"type":"Point","coordinates":[round(x,3) for x in item["ref"]]},
              "geometry_accuracy":"unknown" if item["label"] else "approximate",
              "provenance":{"method":"observed","source_ids":item["source_ids"],"confidence":None,
                 "locator":"; ".join(item["evidence"])+f"; {'medium' if item['medium'] else 'low'}-resolution pixel anchor {at}; observation confidence {rec.get('confidence','unknown')}"+
                   ("; text-label anchor only, not a geographic point" if item["label"] else "; visual marker estimate")}
            }
            if item["label"]:
                feature["label_anchor"]=[round(x,3) for x in item["ref"]]
            features.append(feature)
        if not features: continue
        file=f"regions/reference-{group}.json"
        # This is an extraction partition, not a claimed geographic region boundary.
        coords=[f["geometry"]["coordinates"] for f in features if f["geometry"]]
        bbox=[min(c[0] for c in coords),min(c[1] for c in coords),max(c[0] for c in coords),max(c[1] for c in coords)] if coords else None
        entries.append({"id":f"reference-{group}","path":file,"bbox":bbox})
        write(root/file,{"schema_version":"1.0","kind":"region","id":f"reference-{group}","status":"incomplete","features":features})
        counts[group]={"features":len(features),"point_geometries":len(coords)}
    manifest["regions"]=entries
    write(root/"manifest.json",manifest)
    write(root/"observations/import-report.json",{"status":"incomplete","partitions":counts,"conflicts":conflicts,"skipped":skipped})
    print(json.dumps(counts))
    from full_map import merge
    merge(root)

if __name__=="__main__":
    main()
