"""Select only by post-warmup record cost. Never uses reconstruction or visibility."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from retention import Point,TelSift,Guarded
out=Path(sys.argv[1])
cfg=json.loads((out/'config.json').read_text())
assert cfg['mode']=='live'
pts=[Point(*v['point']) for v in map(json.loads,(out/'send.jsonl').read_text().splitlines()) if 'point' in v]
assert len(pts)==cfg['n']
p=cfg['policy']
w=p['warmup_points']
def evaluate(model):
    n=0
    for pt in pts:
        emitted=model.observe(pt)
        if pt.index>=w: n+=len(emitted)
    return 100*(1-n/(len(pts)-w))
g={h:evaluate(Guarded(p,h)) for h in range(2,21)}
t={d:evaluate(TelSift(dict(p,delta_calm=d))) for d in [.05,.01,.02,.03,.04,.06,.07,.08,.09,.1,.12,.15,.2,.25]}
d=min(t,key=lambda d:abs(t[d]-80))
h=min(g,key=lambda h:abs(g[h]-t[d]))
print('guard',g,'tel',t,'chosen',d,h,t[d],g[h])
(out/'selection.json').write_text(json.dumps(dict(policy=dict(p,delta_calm=d),period=h),indent=2))
(out/'grid.json').write_text(json.dumps(dict(tel=t,guard=g),indent=2))
# Second grid: original delta sweep alone did not reach the 80% target.
# Enumerate min heartbeat only, keeping Hmax, Hact and criticality frozen.
by_min={h:evaluate(TelSift(dict(p,heartbeat_min=h))) for h in range(2,9)}
def score(pair):
    h,k=pair
    a,b=by_min[h],g[k]
    return (round(max(0,abs(a-b)-1),6),round(max(abs(a-80),abs(b-80)),6),round(abs(a-b),6),abs(h-p['heartbeat_min']))
h,k=min(((h,k) for h in by_min for k in g),key=score)
print(by_min,h,k,by_min[h],g[k])
(out/'matched.json').write_text(json.dumps(dict(policy=dict(p,heartbeat_min=h),period=k),indent=2))
(out/'heartbeat-grid.json').write_text(json.dumps(by_min,indent=2))
