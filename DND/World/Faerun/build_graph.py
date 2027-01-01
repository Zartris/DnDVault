"""Build the image-free annotated geographic knowledge graph and semantic layer bundle."""
from collections import defaultdict, Counter
from math import dist
import json
from query import ROOT, search
from full_map import name_key
from terrain_grid import at
from import_observations import read, write


def build(root=ROOT):
    cache=root/'observations/full-map'
    data=search(root);features=data['results'];frame=data['coordinate_system'];w,h=frame['width'],frame['height'];scale=frame['meters_per_unit']
    recon=read(cache/'reconciliation.json'); terrain=read(cache/'terrain-grid.json'); roads=read(cache/'road-corridors.json')
    name_index=defaultdict(list)
    for f in features:name_index[name_key(f['name'])].append(f)
    def resolve(name, prefer_point=True):
        options=name_index[name_key(name)]
        if prefer_point:
            pts=[f for f in options if f.get('geometry')]
            if len(pts)==1:return pts[0]['id']
        else:
            labels=[f for f in options if not f.get('geometry')]
            if len(labels)==1:return labels[0]['id']
        return options[0]['id'] if len(options)==1 else None
    nodes=[];edges=[];issues=[];road_nodes={};road_segments=[]
    for f in features:
        node={k:f[k] for k in ('id','name','category','geometry','label_anchor','note_path','provenance') if k in f}
        node['kind']='named-feature';node['region']=f['region'];node['status']=f['status']
        if f.get('geometry') and f['geometry']['type']=='Point':
            node['terrain_sample']=at(terrain,*f['geometry']['coordinates'])['cell_id']
        nodes.append(node)
    # Generalized visual river segments and terrain/island envelopes remain
    # separate from physical point geometry and from canonical boundaries.
    geometry_observations=[];geom_issues=[];geometry_review_tiles=set()
    node_by_id={n['id']:n for n in nodes}
    for batch in sorted(cache.glob('geometry-*.json')):
        group=read(batch)
        geometry_review_tiles.update(group.get('reviewed_tile_ids',[]))
        for kind,items in [('river',group.get('rivers',[])),('area',group.get('areas',[]))]:
            for i,o in enumerate(items):
                fid=resolve(o['name'],False)
                if fid is None:
                    geom_issues.append({'name':o['name'],'source':batch.name,'reason':'No unambiguous corresponding named feature'});continue
                if kind=='river':
                    pts=o['xy'];assert len(pts)>=2 and all(0<=x<=w and 0<=y<=h for x,y in pts)
                    geometry={'type':'LineString','coordinates':[[x,h-y] for x,y in pts]}
                    purpose='generalized-visible-river-trace'
                else:
                    l,t,r,b=o['bounds'];assert 0<=l<r<=w and 0<=t<b<=h
                    geometry={'type':'Polygon','coordinates':[[[l,h-t],[r,h-t],[r,h-b],[l,h-b],[l,h-t]]]}
                    purpose='coarse-observed-envelope-not-boundary'
                observation={'id':f'{batch.stem}-{kind}-{i:03d}','feature_id':fid,'name':o['name'],'purpose':purpose,'geometry':geometry,'source_id':'vault-medium-map','tile_ids':o['tile_ids'],'note':o['note'],'accuracy':'approximate','partial_or_uncertain':True}
                geometry_observations.append(observation)
    # Reconcile duplicate overlapping area envelopes conservatively. Disconnected
    # patches (e.g. northern/southern Sword Mountains) remain separate observations.
    def box(o):
        pts=o['geometry']['coordinates'][0]
        return [min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]
    def overlap(a,b):
        aa=(a[2]-a[0])*(a[3]-a[1]);bb=(b[2]-b[0])*(b[3]-b[1])
        inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
        return inter/min(aa,bb) if min(aa,bb)>0 else 0
    reconciled=[]
    for o in geometry_observations:
        o['source_observation_ids']=[o['id']]
        candidate=None
        for other in reconciled:
            if o['feature_id']!=other['feature_id'] or o['purpose']!=other['purpose']:continue
            if o['geometry']['type']=='Polygon' and overlap(box(o),box(other))>=.55:
                candidate=other;break
            if o['geometry']['type']=='LineString':
                # The start and sampled course must match, even if a partial trace
                # stops earlier. Retain the longer observed centerline, not a synthetic join.
                from query import line_distance
                a=o['geometry']['coordinates'];b=other['geometry']['coordinates']
                short,long=(a,b) if len(a)<=len(b) else (b,a)
                if dist(a[0],b[0])<=40 and sum(line_distance(p,long)<=90 for p in short)/len(short)>=.85:
                    candidate=other;break
        if candidate is None:
            reconciled.append(o);continue
        candidate['source_observation_ids'].extend(o['source_observation_ids'])
        candidate['tile_ids']=sorted(set(candidate['tile_ids']+o['tile_ids']))
        candidate['note']+=' | Also observed: '+o['note']
        if o['geometry']['type']=='Polygon':
            a,b=box(o),box(candidate);l,bot,r,t=min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3]);candidate['geometry']['coordinates']=[[[l,t],[r,t],[r,bot],[l,bot],[l,t]]]
        elif len(o['geometry']['coordinates'])>len(candidate['geometry']['coordinates']):candidate['geometry']=o['geometry']
    geometry_observations=reconciled
    for o in geometry_observations:node_by_id[o['feature_id']].setdefault('observed_geometry_ids',[]).append(o['id'])
    connected={}
    for relation in recon['reported_relations']:
        a,b=resolve(relation['from']),resolve(relation['to']);rid=resolve(relation['name'],False)
        if not a or not b or not rid:
            issues.append({'reason':'Unresolved name for relation','observation':relation});continue
        water=any(word in relation['name'].lower() for word in ('river','water','run'))
        typ='observed-river-association' if water else 'observed-road-association'
        if 'not connected directly' in relation['evidence']:typ='road-passes-near'
        key=(typ,rid,*sorted((a,b)))
        if key in connected:
            connected[key]['evidence'].append({'tile_id':relation['tile_id'],'description':relation['evidence']});continue
        edge={'source':a,'target':b,'type':typ,'via':rid,'evidence':[{'tile_id':relation['tile_id'],'description':relation['evidence']}],'directed':False,'confidence':'approximate-map-observation','travel_verified':False}
        edges.append(edge);connected[key]=edge
    # Same-island containment was visually reviewed by the western tile reader.
    associations=[('Uttersea','Tuern'),('Ruins of Ascarl','Trisk'),('Ulf of Thuger','Trisk'),('Vilkstead','Utherall'),('Gundbarg','Gundarlun'),('Ruathym','Ruathym'),('Rogarsheim','Norland'),('Iron Keep','Omans Isle'),('Caer Moray','Moray'),('Dynnegall','Moray'),('Farview','Moray'),('Caer Corwell','Gwynneth'),('Caer Westphal','Snowdown'),('Dernal Forest','Alaron'),('Fairheight Range','Alaron'),('Trollclaw Range','Moray'),('Myrloch Vale','Gwynneth')]
    for a,b in associations:
        aid,bid=resolve(a),resolve(b,False)
        if aid and bid and aid!=bid:edges.append({'source':aid,'target':bid,'type':'observed-on-island','directed':True,'confidence':'approximate-map-observation','evidence':[{'description':'Visually observed placement on the named island in western tile review.'}],'travel_verified':False})
    # Proximity edges are mathematical, not assertions about roads or lore.
    points=[f for f in features if f.get('geometry') and f['geometry']['type']=='Point']
    for i,a in enumerate(points):
        for b in points[i+1:]:
            km=dist(a['geometry']['coordinates'],b['geometry']['coordinates'])*scale/1000
            if km<=100:edges.append({'source':a['id'],'target':b['id'],'type':'within-100-km-straight-line','directed':False,'distance_km_estimate':round(km,2),'confidence':'derived-from-approximate-coordinates','travel_verified':False})
    vw,vh=roads['view_size_px']
    def ref(p):return [round(p[0]*w/vw,2),round(h-p[1]*h/vh,2)]
    for c in roads['corridors']:
        path=[ref(p) for p in c['xy']];a='road-node-'+c['from'];b='road-node-'+c['to']
        for rid,xy in [(a,path[0]),(b,path[-1])]:
            if rid in road_nodes and dist(xy,road_nodes[rid]['geometry']['coordinates'])>0.1:raise ValueError(f'Inconsistent road junction {rid}')
            road_nodes[rid]={'id':rid,'kind':'approximate-road-junction','name':rid.removeprefix('road-node-').replace('-',' '),'geometry':{'type':'Point','coordinates':xy},'confidence':'approximate-overview'}
        road_id=resolve(c['name'],False) if c['name'] else None
        length=sum(dist(p,q) for p,q in zip(path,path[1:]))*scale/1000
        edge={'id':'road-'+c['id'],'source':a,'target':b,'type':'visible-road-corridor-estimate','name':c['name'] or 'Unnamed road corridor','directed':False,'geometry':{'type':'LineString','coordinates':path},'distance_km_estimate':round(length,1),'confidence':'approximate-overview','travel_verified':False,'source_id':'vault-medium-map'}
        if road_id:edge['via']=road_id
        edges.append(edge);road_segments.append(edge)
    nodes.extend(road_nodes.values())
    for f in points:
        candidates=sorted((dist(f['geometry']['coordinates'],n['geometry']['coordinates']),nid) for nid,n in road_nodes.items())
        if candidates and candidates[0][0]<=75:
            d,nid=candidates[0];edges.append({'source':f['id'],'target':nid,'type':'near-visible-road-junction','directed':False,'distance_km_estimate':round(d*scale/1000,1),'confidence':'derived-from-approximate-coordinates','travel_verified':False})
    # Existing explicit relations, if any, are preserved as separate evidence.
    for f in features:
        for r in f.get('relations',[]):edges.append({'source':f['id'],'target':r['target'],'type':r['type'],'directed':True,'confidence':'existing-vault-relation'})
    valid_ids={n['id'] for n in nodes}
    assert len(valid_ids)==len(nodes)
    assert all(e['source'] in valid_ids and e['target'] in valid_ids for e in edges)
    counts=Counter(e['type'] for e in edges)
    graph={'schema_version':'1.0','dataset_status':'incomplete','coverage':{k:recon[k] for k in ['tile_count','reviewed_count','reviewed_entire_frame','raw_observations','total_features','unresolved_count']},'geometry_reviewed_tile_count':len(geometry_review_tiles),'coordinate_system':frame,'source_sha256':recon['source_sha256'],'status_explanation':'Entire image frame has been reviewed. Geometry and thematic completeness are not certified. Road corridors are approximate and terrain cells are color-signature samples; neither implies traversability.','terrain_grid_path':'observations/full-map/terrain-grid.json','terrain_graph':{'representation':'implicit regular grid with four-neighbour adjacency; graph nodes have optional terrain_sample cell ID','cells':terrain['rows']*terrain['columns'],'in_frame_cells':sum(c!='X' for row in terrain['cells'] for c in row),'cell_size_reference_units':terrain['cell_size_reference_units']},'counts':{'named_features':len(features),'feature_points':len(points),'label_only':len(features)-len(points),'road_junctions':len(road_nodes),'road_corridors':len(road_segments),'river_traces':sum(o['purpose']=='generalized-visible-river-trace' for o in geometry_observations),'area_envelopes':sum(o['purpose']=='coarse-observed-envelope-not-boundary' for o in geometry_observations),'edges':len(edges),'edge_types':dict(counts)},'nodes':nodes,'edges':edges,'geometry_observations':geometry_observations,'unresolved_geometry_observations':geom_issues,'unresolved_relations':issues}
    write(root/'knowledge-graph.json',graph)
    return graph

if __name__=='__main__':print(json.dumps(build()['counts'],indent=2))
