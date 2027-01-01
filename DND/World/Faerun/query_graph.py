"""Image-free queries of named features, map observations and approximate road topology."""
import argparse
import json
from collections import defaultdict, deque
from query import ROOT, search, geometry_distance
from import_observations import read
from terrain_grid import at


def connections(graph, node_id):
    if node_id not in {n['id'] for n in graph['nodes']}:raise ValueError('Unknown graph node')
    return [e for e in graph['edges'] if node_id in (e['source'],e['target']) or node_id==e.get('via')]


def road_path(graph, source, target):
    """Return a shortest-edge schematic path, never a guaranteed travel route."""
    adjacency=defaultdict(list)
    for e in graph['edges']:
        if e['type']!='visible-road-corridor-estimate':continue
        adjacency[e['source']].append((e['target'],e));adjacency[e['target']].append((e['source'],e))
    if source not in adjacency or target not in adjacency:raise ValueError('Choose road-node IDs present in the graph')
    q=deque([source]);prev={source:None}
    while q:
        u=q.popleft()
        if u==target:break
        for v,e in adjacency[u]:
            if v not in prev:prev[v]=(u,e);q.append(v)
    if target not in prev:return {'connected':False,'warning':'No continuous visible corridor in cached graph; no route is inferred.'}
    path=[];u=target
    while u!=source:
        u,e=prev[u];path.append(e)
    path.reverse()
    return {'connected':True,'warning':'Schematic map corridor only, not a verified traversable or shortest-distance route.','segments':path,'distance_km_estimate':round(sum(e['distance_km_estimate'] for e in path),1)}


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--node');g.add_argument('--terrain',nargs=2,type=float,metavar=('X','Y'));g.add_argument('--road-path',nargs=2,metavar=('SOURCE_ID','TARGET_ID'));g.add_argument('--geometry-near',nargs=2,type=float,metavar=('X','Y'));g.add_argument('--summary',action='store_true');args=p.parse_args()
    graph=read(ROOT/'knowledge-graph.json')
    try:
        if args.node:
            ids={n['id'] for n in graph['nodes']};nid=args.node
            if nid not in ids:
                matches=search(ROOT,nid)['results']
                if len(matches)!=1:raise ValueError('Choose one exact node ID or name')
                nid=matches[0]['id']
            out={'node':next(n for n in graph['nodes'] if n['id']==nid),'edges':connections(graph,nid),'observed_geometries':[o for o in graph.get('geometry_observations',[]) if o['feature_id']==nid],'warning':graph['status_explanation']}
        elif args.terrain:out=at(read(ROOT/graph['terrain_grid_path']),*args.terrain)
        elif args.road_path:out=road_path(graph,*args.road_path)
        elif args.geometry_near:
            scale=graph['coordinate_system']['meters_per_unit']
            nearby=[{**o,'distance_km_estimate':round(geometry_distance(args.geometry_near,o['geometry'])*scale/1000,2)} for o in graph.get('geometry_observations',[])]
            out={'warning':'Distances to partial river traces and crude bounding envelopes, not actual geographic boundaries. Zero distance to an envelope does not establish containment.','results':sorted(nearby,key=lambda o:o['distance_km_estimate'])[:10]}
        else:out={k:graph[k] for k in ('dataset_status','coverage','geometry_reviewed_tile_count','counts','terrain_graph','status_explanation')}
    except ValueError as exc:p.error(str(exc))
    print(json.dumps(out,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
