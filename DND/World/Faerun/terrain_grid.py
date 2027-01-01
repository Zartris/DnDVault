"""Cache coarse cartographic terrain evidence from the user's existing map.

This is a semantic sample grid, not a reconstruction of illustration or authoritative
terrain boundaries. Each 100x100 native pixel cell is classified from aggregate color;
class names describe map appearance. The cache is image-free and four-neighbour traversal
is implicit. Rebuild requires Pillow and NumPy; normal graph queries do not.
"""
import argparse
import hashlib
import json
from pathlib import Path
from query import ROOT

EXPECTED='cf15c443d1f3cf161d9f2fe4f735835c4cf27f153f683ef118215dbfeed20b9c'
LEGEND={'W':'water-like','F':'forest-like','G':'green-open-land-like','T':'tan-land-like','I':'pale-neutral-ice-like','R':'dark-neutral-rugged-like','M':'mixed-or-uncertain','X':'outside-cartographic-frame'}


def generate(image, destination):
    import numpy as np
    from PIL import Image
    if hashlib.sha256(image.read_bytes()).hexdigest()!=EXPECTED: raise ValueError('Unexpected map source digest')
    with Image.open(image) as im: a=np.asarray(im.convert('RGB'))
    h,w,_=a.shape; size=100
    assert (w,h)==(10200,6600)
    cells=a.reshape(h//size,size,w//size,size,3).transpose(0,2,1,3,4).reshape(h//size,w//size,size*size,3)
    # Suppress near-black ink and near-white label outlines in aggregate estimates.
    means=cells.mean(axis=2);r,g,b=means.transpose(2,0,1)
    std=cells.std(axis=2).mean(axis=-1)
    codes=np.full(r.shape,'M'); strength=np.full(r.shape,1,dtype=int)
    def apply(code, mask, strong):
        codes[mask]=code; strength[mask]=2;strength[mask&strong]=3
    apply('G',(g-r>2)&(g-b>14)&(r>135),(g-r>12)&(g-b>28)&(r>160))
    apply('T',(r-g>3)&(r-b>20),(r-g>9)&(r-b>32))
    apply('R',(np.abs(r-b)<16)&(np.abs(g-r)<16)&(r<193)&(std>38),(np.abs(r-b)<9)&(std>54))
    apply('I',(r>198)&(np.abs(r-b)<15)&(np.abs(g-r)<12),(r>217)&(np.abs(r-b)<8))
    apply('F',(g-r>20)&(g-b>11)&(r<156),(g-r>35)&(g-b>19)&(r<130))
    apply('W',(b-r>24)&(g-r>15)&(b-g>1),(b-r>45)&(g-r>30)&(b-g>8))
    yy,xx=np.indices(codes.shape)
    # Interior frame estimated from printed map border, not its decorative parchment margin.
    outside=((xx+.5)*size<210)|((xx+.5)*size>9970)|((yy+.5)*size<210)|((yy+.5)*size>6400)
    codes[outside]='X';strength[outside]=0
    data={'schema_version':'1.0','source_id':'vault-medium-map','source_sha256':EXPECTED,'image_size_px':[w,h],'cell_size_reference_units':size,'columns':w//size,'rows':h//size,'row_order':'north to south; each row west to east','legend':LEGEND,'strength_legend':{'0':'outside frame','1':'uncertain','2':'moderate color signature','3':'strong color signature—not geographic certainty'},'classification':'Approximate cartographic color signatures inferred from aggregate RGB and texture; not official terrain boundaries, elevations, passability, or canonical biomes. Some coast/forest/hill/ice/desert cells may be mixed or misclassified.','adjacency':'four orthogonal neighboring in-frame cells; adjacency is spatial only, never travel permission','cells':[''.join(row) for row in codes],'strength':[''.join(str(i) for i in row) for row in strength]}
    destination.write_text(json.dumps(data,indent=2)+'\n')
    return data


def at(data, x, y):
    w,h=data['image_size_px'];s=data['cell_size_reference_units']
    if not 0<=x<w or not 0<=y<h: raise ValueError('Coordinate outside reference frame')
    row=data['rows']-1-int(y//s);col=int(x//s)
    code=data['cells'][row][col];strength=data['strength'][row][col]
    return {'cell_id':f'terrain-{row:02d}-{col:03d}','row':row,'column':col,'class':data['legend'][code], 'color_signature_strength':data['strength_legend'][strength], 'bbox':[col*s,h-(row+1)*s,(col+1)*s,h-row*s], 'adjacent_cell_ids':[f'terrain-{r:02d}-{c:03d}' for r,c in [(row-1,col),(row+1,col),(row,col-1),(row,col+1)] if 0<=r<data['rows'] and 0<=c<data['columns'] and data['cells'][r][c]!='X']}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--image',type=Path,default=ROOT/'../../images/Maps/Sword-Coast-Map_MedRes-min.jpg');args=parser.parse_args()
    generate(args.image,ROOT/'observations/full-map/terrain-grid.json')
