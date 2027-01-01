"""Render optional static validation preview (not part of the backend)."""
from pathlib import Path
import argparse
from query import ROOT, search
from import_observations import read


def render(output, root=ROOT, terrain=False):
    from PIL import Image,ImageDraw,ImageFont
    graph=read(root/'knowledge-graph.json');data=search(root);frame=data['coordinate_system'];w,h=frame['width'],frame['height']
    with Image.open(root/'../../images/Maps/Sword-Coast-Map_MedRes-min.jpg') as source:
        background=source.resize((3600,2329),Image.Resampling.LANCZOS).convert('RGBA')
    W,H=background.size
    layer=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(layer)
    def p(xy):return (xy[0]*W/w,(h-xy[1])*H/h)
    def line(points,color,width=4):d.line([p(x) for x in points],fill=color,width=width,joint='curve')
    if terrain:
        grid=read(root/'observations/full-map/terrain-grid.json');color={'W':(0,120,255,49),'F':(0,220,85,65),'G':(150,236,64,48),'T':(255,154,0,55),'I':(244,246,255,60),'R':(112,82,255,50),'M':(180,170,155,25)};s=grid['cell_size_reference_units']
        for r,row in enumerate(grid['cells']):
            for c,code in enumerate(row):
                if code in color:d.rectangle((c*s*W/w,r*s*H/h,(c+1)*s*W/w,(r+1)*s*H/h),fill=color[code])
    for o in graph['geometry_observations']:
        g=o['geometry']
        if g['type']=='LineString':line(g['coordinates'],(0,170,255,235),5)
        else:
            # Dashed rectangles deliberately communicate envelope rather than boundary.
            pts=[p(x) for x in g['coordinates'][0]]
            from math import dist
            for a,b in zip(pts,pts[1:]):
                length=dist(a,b);n=max(1,int(length/14))
                for i in range(n):
                    z=i/n;end=min(1,(i+.62)/n);d.line([(a[0]+(b[0]-a[0])*z,a[1]+(b[1]-a[1])*z),(a[0]+(b[0]-a[0])*end,a[1]+(b[1]-a[1])*end)],fill=(255,200,30,225),width=3)
    for e in graph['edges']:
        if e['type']=='visible-road-corridor-estimate':line(e['geometry']['coordinates'],(252,53,21,235),5)
    for f in data['results']:
        point=f.get('geometry') and f['geometry']['type']=='Point';xy=f['geometry']['coordinates'] if point else f.get('label_anchor')
        if xy is None:continue
        x,y=p(xy);r=8
        if point and 'vault-leaflet-markers' in f['provenance']['source_ids']:d.rectangle((x-r,y-r,x+r,y+r),fill=(160,130,244,240),outline=(24,15,39,255),width=2)
        elif point:d.ellipse((x-r,y-r,x+r,y+r),fill=(34,237,144,240),outline=(12,35,23,255),width=2)
        else:d.rectangle((x-r,y-r,x+r,y+r),outline=(254,204,62,255),width=3)
    img=Image.alpha_composite(background,layer).convert('RGB');header=Image.new('RGB',(W,H+170),(23,33,36));header.paste(img,(0,170));d=ImageDraw.Draw(header)
    font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';big=ImageFont.truetype(font,48);small=ImageFont.truetype(font,27)
    d.text((40,20),'Faerûn — full-frame geographic graph validation',font=big,fill=(245,247,247))
    n=graph['counts'];d.text((40,79),f"20/20 tiles reviewed  •  {n['named_features']} named features  •  {n['road_corridors']} road corridors  •  {n['river_traces']} partial river traces  •  {n['area_envelopes']} coarse area envelopes",font=small,fill=(218,232,224))
    d.text((40,117),'Green: point   |   Purple: existing pin   |   Gold: printed label   |   Orange: road corridor   |   Blue: river trace   |   Dashed gold: coarse envelope, not boundary',font=small,fill=(230,230,220))
    header.save(output)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('--terrain',action='store_true');args=p.parse_args();render(args.output,terrain=args.terrain)
