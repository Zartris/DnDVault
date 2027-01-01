"""Merge cached, overlapping native-resolution tile observations into the reference index.

No image decoding, network access, or OCR is performed during rebuild. Every raw
observation is retained; label anchors are never promoted to physical positions.
"""
from collections import Counter, defaultdict
from pathlib import Path
from math import dist
from statistics import median
import json
from import_observations import slug, read, write
from query import ROOT


def name_key(name):
    s=slug(name.replace('’', "'").replace('‘', "'"))
    return s.removeprefix('the-')


def anchor(f):
    g=f.get('geometry')
    return g['coordinates'] if g and g['type']=='Point' else f.get('label_anchor')


def merge(root=ROOT):
    cache=root/'observations'/'full-map'
    if not (cache/'plan.json').exists():
        return
    plan=read(cache/'plan.json')
    w,h=plan['image_size']
    manifest=read(root/'manifest.json')
    assert [w,h]==[manifest['coordinate_system']['width'],manifest['coordinate_system']['height']]
    tile_index={t['tile_id']:t for t in plan['tiles']}
    reviews={}
    evidence=[]
    raw_relations=[]
    for path in sorted(cache.glob('batch-*.json')):
        for tile in read(path)['tiles']:
            tid=tile['tile_id']
            if tid not in tile_index or tid in reviews: raise ValueError(f'Invalid or repeated tile review {tid}')
            l,t,r,b=tile_index[tid]['bounds']
            reviews[tid]={'tile_id':tid,'bounds_px':[l,t,r,b],'reviewed':tile['reviewed'],'unresolved':tile.get('unresolved',[]),'observations':len(tile['observations']),'cache_file':path.name}
            for i,o in enumerate(tile['observations']):
                x,y=o['xy']
                if not 0<=x<=r-l or not 0<=y<=b-t: raise ValueError(f'Outside tile {tid}: {o}')
                if o['anchor'] not in ('point','label') or not slug(o['name']) or not slug(o['kind']): raise ValueError(f'Invalid observation {o}')
                evidence.append({**o,'tile_id':tid,'ref_xy':[round(l+x,3),round(h-t-y,3)],'locator':f'observations/full-map/{path.name}#{tid}/observations/{i}'})
            for o in tile.get('relations',[]): raw_relations.append({**o,'tile_id':tid})
    # Existing seed records and first-pass observations retain their IDs and coordinates.
    regions={}
    base=[]
    for e in manifest['regions']:
        if e['id']=='reference-full-map': continue
        d=read(root/e['path']); regions[e['id']]=(e,d)
        base.extend(d['features'])
    by_name=defaultdict(list)
    ids={f['id'] for f in base}
    for f in base: by_name[name_key(f['name'])].append(f)
    new=[]; matches=[]; conflicts=[]
    # Highest-quality, physical observations first; nearby duplicate label anchors
    # never override preexisting physical markers. Distant repeated area labels
    # retain separate evidence on the same semantic feature.
    conf={'high':3,'medium':2,'low':1}
    for o in sorted(evidence,key=lambda o:(o['anchor']!='point',-conf.get(str(o['confidence']).lower(),0),o['tile_id'],o['name'])):
        key=name_key(o['name']); p=o['ref_xy']; is_point=o['anchor']=='point'
        same=by_name[key]
        exact=[f for f in same if bool(f.get('geometry'))==is_point]
        choices=sorted(exact,key=lambda f:dist(anchor(f),p) if anchor(f) else float('inf'))
        found=None
        if choices:
            best=choices[0]; delta=dist(anchor(best),p)
            if not is_point or delta<=110: found=best
            else:
                conflicts.append({'observation':o,'reason':'same-name physical locations differ by more than 110 reference units','existing_id':best['id'],'separation':round(delta,1)})
                continue
        elif same:
            best=min(same,key=lambda f:dist(anchor(f),p) if anchor(f) else float('inf'))
            if dist(anchor(best),p)<=175:
                if is_point and not best['geometry']:
                    # Only new tile-derived records may be upgraded. Preserve previous records exactly.
                    if best in new:
                        best['geometry']={'type':'Point','coordinates':p};best['geometry_accuracy']='approximate'
                        best['provenance']['locator']+='; physical symbol '+o['locator']
                    else:
                        conflicts.append({'observation':o,'reason':'existing label-only record has a nearby new point: manual reconciliation required','existing_id':best['id']})
                found=best
        if found:
            matches.append({'feature_id':found['id'],'observation':o['locator'],'coordinate':p,'anchor':o['anchor']})
            continue
        category=slug(o['kind']); fid=slug(o['name'])
        if fid in ids: fid+=('-point' if is_point else '-area')
        if fid in ids:
            n=2
            while f'{fid}-{n}' in ids: n+=1
            fid=f'{fid}-{n}'
        f={'id':fid,'name':o['name'],'category':category,'status':'incomplete','geometry':{'type':'Point','coordinates':p} if is_point else None,'geometry_accuracy':'approximate' if is_point else 'unknown','provenance':{'method':'observed','source_ids':['vault-medium-map'],'confidence':None,'locator':o['locator']+f'; visual {o["anchor"]} anchor; confidence {o["confidence"]}'}}
        if not is_point:f['label_anchor']=p
        ids.add(fid);new.append(f);by_name[key].append(f)
        matches.append({'feature_id':fid,'observation':o['locator'],'coordinate':p,'anchor':o['anchor']})
    # Refine previously observed low-res points using consistent high-confidence
    # medium-resolution symbol anchors. Never move manually authored vault pins.
    observations_by_id=defaultdict(list)
    observed_by_locator={o['locator']:o for o in evidence}
    for match in matches:
        o=observed_by_locator[match['observation']]
        if o['anchor']=='point' and str(o['confidence']).lower()=='high':observations_by_id[match['feature_id']].append(o)
    refined=[]
    for region_id,(entry,region_data) in regions.items():
        if region_id=='sword-coast':continue
        for f in region_data['features']:
            if not f.get('geometry') or f['geometry']['type']!='Point':continue
            obs=observations_by_id[f['id']]
            if not obs:continue
            p=[round(median([o['ref_xy'][i] for o in obs]),3) for i in range(2)]
            if any(dist(p,o['ref_xy'])>15 for o in obs):
                conflicts.append({'existing_id':f['id'],'reason':'native symbol estimates disagree by >15 units','observations':obs});continue
            old=f['geometry']['coordinates'];delta=dist(old,p)
            if delta>0:
                refined.append({'feature_id':f['id'],'previous_coordinates':old,'coordinates':p,'displacement_units':round(delta,3),'evidence':[o['locator'] for o in obs]})
                f['geometry']['coordinates']=p;f['geometry_accuracy']='approximate'
                prov=f['provenance'];prov['source_ids']=list(dict.fromkeys([*prov['source_ids'],'vault-medium-map']))
                prov['locator']=prov['locator'].split('; full-frame medium symbol refinement:')[0]+'; full-frame medium symbol refinement: '+', '.join(o['locator'] for o in obs)
        locs=[f['geometry']['coordinates'] for f in region_data['features'] if f.get('geometry') and f['geometry']['type']=='Point']
        if locs:entry['bbox']=[min(p[0] for p in locs),min(p[1] for p in locs),max(p[0] for p in locs),max(p[1] for p in locs)]
        write(root/entry['path'],region_data)
    region='reference-full-map'; path=f'regions/{region}.json'
    new.sort(key=lambda f:f['id'])
    write(root/path,{'schema_version':'1.0','kind':'region','id':region,'status':'incomplete','features':new})
    manifest['regions']=[e for e,d in regions.values()]+[{'id':region,'path':path,'bbox':[0,0,w,h]}]
    manifest.update({'knowledge_graph_path':'knowledge-graph.json','terrain_grid_path':'observations/full-map/terrain-grid.json','coverage_report_path':'observations/full-map/reconciliation.json'})
    write(root/'manifest.json',manifest)
    missing=sorted(set(tile_index)-{tid for tid,r in reviews.items() if r['reviewed']})
    report={'source_sha256':'cf15c443d1f3cf161d9f2fe4f735835c4cf27f153f683ef118215dbfeed20b9c','tile_count':len(tile_index),'reviewed_count':len(tile_index)-len(missing),'missing_tiles':missing,'reviewed_entire_frame':not missing,'raw_observations':len(evidence),'new_features':len(new),'base_features':len(base),'total_features':len(base)+len(new),'unresolved_count':sum(len(t['unresolved']) for t in reviews.values()),'matches':matches,'point_refinements':refined,'conflicts':conflicts,'tiles':[reviews[tid] for tid in sorted(reviews)],'reported_relations':raw_relations,'scope':'Full-frame visual review is not proof every printed label, route, or terrain boundary was identified.'}
    write(cache/'reconciliation.json',report)
    return report

if __name__=='__main__':
    report=merge()
    if report:print(json.dumps({k:v for k,v in report.items() if k not in ('matches','tiles','conflicts','reported_relations')},indent=2))
