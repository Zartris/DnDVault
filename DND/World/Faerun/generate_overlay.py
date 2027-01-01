"""Generate an original clickable validation view over the existing local vault image."""
import json
from pathlib import Path
from query import ROOT, search

TEMPLATE="""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Faerûn reference validation</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#182023;color:#e8eeee;font:14px system-ui,sans-serif}
header{padding:14px 18px;display:flex;flex-wrap:wrap;align-items:center;gap:12px;border-bottom:1px solid #495356}h1{font-size:20px;margin:0}input,button,select{font:inherit}
input[type=search]{background:#263033;border:1px solid #59686b;color:#e8eeee;padding:8px;border-radius:6px;min-width:200px}label{display:flex;gap:6px;align-items:center}
main{display:grid;grid-template-columns:minmax(0,1fr) 310px;height:calc(100vh - 76px)}#viewport{overflow:auto;background:#111719}#map{position:relative;width:1200px;max-width:none;line-height:0}#map img{display:block;width:100%;height:auto}
.pin{position:absolute;transform:translate(-50%,-50%);width:12px;height:12px;padding:0;border:2px solid #12231f;border-radius:50%;background:#34f0b0;box-shadow:0 0 0 1px #fff;cursor:pointer}
.pin.label{background:transparent;border:2px solid #ffbd51;box-shadow:0 0 0 1px #211100;width:13px;height:13px;border-radius:2px}
.pin:hover,.pin:focus,.pin.selected{outline:2px solid white;z-index:2;scale:1.35}.pin[hidden]{display:none}
aside{padding:16px;overflow:auto;background:#263033;border-left:1px solid #536064;line-height:1.45}aside h2{margin:0 0 8px;font-size:20px}aside small{color:#c0cccc}aside a{color:#80e7c6;overflow-wrap:anywhere}#list{margin-top:16px;border-top:1px solid #59686b;padding-top:8px}
#list button{display:block;text-align:left;width:100%;color:#e8eeee;background:none;border:0;border-bottom:1px solid #405052;padding:7px;cursor:pointer}#list button:hover{background:#37464a}.legend{color:#e0e6e5;font-size:12px}
@media(max-width:700px){main{grid-template-columns:1fr;grid-template-rows:minmax(300px,65vh) auto;height:auto}aside{border-left:0;border-top:1px solid #536064}header{padding:10px}#map{width:1000px}}
</style></head>
<body><header><h1>Faerûn reference validation</h1><input id="search" type="search" placeholder="Find a location…" aria-label="Find a location">
<label><input id="labels" type="checkbox" checked>Label-only anchors</label>
<label>Zoom <input id="zoom" type="range" min="700" max="10200" step="100" value="1800"></label>
<span id="count" class="legend"></span><span class="legend">● approximate point · □ printed label, not a location</span></header>
<main><div id="viewport"><div id="map"><img src="../../images/Maps/Sword-Coast-Map_MedRes-min.jpg" alt="Existing vault reference map"></div></div>
<aside><h2 id="name">Select a marker</h2><p id="details">This is an incomplete reference index. Coordinates and categories are approximate; label-only positions are not settlement or terrain geometry.</p><div id="list"></div></aside></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const data=JSON.parse(document.getElementById('data').textContent); const frame=data.coordinate_system; const features=data.results;
const map=document.getElementById('map'), viewport=document.getElementById('viewport'), list=document.getElementById('list'), search=document.getElementById('search'), labels=document.getElementById('labels');
const nodes=new Map();
function location(f){return f.geometry?.type==='Point'?f.geometry.coordinates:f.label_anchor||null}
function labelOnly(f){return !f.geometry&&!!f.label_anchor}
function show(f, recenter=false){
  document.getElementById('name').textContent=f.name;
  const details=document.getElementById('details');details.replaceChildren();
  const add=(text)=>{const p=document.createElement('p');p.textContent=text;details.appendChild(p)};
  add(f.category+' · '+(labelOnly(f)?'Printed label only; do not use as a settlement location':'Approximate reference point'));
  const p=location(f);if(p)add('Reference coordinates: '+p.map(v=>v.toFixed(1)).join(', '));
  add(f.provenance.locator||'Source: '+f.provenance.source_ids.join(', '));
  if(f.note_path){const a=document.createElement('a');a.textContent='Open note: '+f.note_path;a.href='../../../'+f.note_path.split('/').map(encodeURIComponent).join('/');details.appendChild(a)}
  for(const n of nodes.values())n.classList.remove('selected');nodes.get(f.id)?.classList.add('selected');
  if(recenter&&p){viewport.scrollLeft=p[0]/frame.width*map.clientWidth-viewport.clientWidth/2;viewport.scrollTop=(1-p[1]/frame.height)*map.clientHeight-viewport.clientHeight/2;}
}
for(const f of features){const p=location(f);if(!p)continue;const n=document.createElement('button');n.className='pin'+(labelOnly(f)?' label':'');n.title=f.name;n.setAttribute('aria-label',f.name);n.style.left=(100*p[0]/frame.width)+'%';n.style.top=(100*(1-p[1]/frame.height))+'%';n.onclick=()=>show(f);map.appendChild(n);nodes.set(f.id,n)}
function filter(){let q=search.value.toLowerCase();let visible=0;list.replaceChildren();for(const f of features){const ok=(!q||[f.name,f.id,f.category].some(x=>x.toLowerCase().includes(q)))&&(labels.checked||!labelOnly(f));const n=nodes.get(f.id);if(n)n.hidden=!ok;if(!ok)continue;visible++;const b=document.createElement('button');b.textContent=f.name+' · '+f.category+(labelOnly(f)?' (label only)':'');b.onclick=()=>show(f,true);list.appendChild(b)}
document.getElementById('count').textContent=visible+' of '+features.length+' records · incomplete dataset'}
search.oninput=filter;labels.onchange=filter;document.getElementById('zoom').oninput=e=>{map.style.width=e.target.value+'px'};map.style.width=document.getElementById('zoom').value+'px';filter();
</script></body></html>"""
def generate(root=ROOT):
    data=search(root)
    content=json.dumps(data,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    path=root/"overlay.html"
    path.write_text(TEMPLATE.replace("__DATA__",content),encoding="utf-8")
    return path

if __name__ == "__main__":
    print(generate())
