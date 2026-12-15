"""Worst-case post-warmup record budget over two pilot traces. No quality input."""
from pathlib import Path
import json,sys,itertools
sys.path.insert(0,str(Path.cwd()))
from retention import Guarded,TelSift,Point
dirs=[Path('results/pre-live-1215131529'),Path('results/pre-live-1215131819')]
inputs=[[Point(*v['point']) for v in map(json.loads,(d/'send.jsonl').read_text().splitlines()) if 'point' in v] for d in dirs]
p=json.loads((dirs[0]/'config.json').read_text())['policy']
def cost(m,x):
    n=0
    for i,pt in enumerate(x):
        y=m.observe(pt)
        if i>=100:n+=len(y)
    return n
guards={k:[cost(Guarded(p,k),x) for x in inputs] for k in range(2,21)}
grid=[]
for h,d in itertools.product(range(2,9),[.05,.01,.02,.03,.04,.06,.07,.08,.09,.1,.12,.15,.2,.25]):
    tc=[cost(TelSift(dict(p,heartbeat_min=h,delta_calm=d)),x) for x in inputs]
    for k,gc in guards.items():
        gap=max(abs(t-g) for t,g in zip(tc,gc))
        target=max(abs(n-60) for n in tc+gc)
        grid.append(dict(h=h,d=d,k=k,tel=tc,guard=gc,gap=gap,target=target))
grid.sort(key=lambda r:(max(0,r['gap']-3),r['target'],r['gap'],abs(r['d']-.05),8-r['h']))
print(grid[:3])
Path('results/pilot-budget.json').write_text(json.dumps(grid,indent=1))
best=grid[0]
Path('pilot/candidate.json').write_text(json.dumps(dict(policy=dict(p,heartbeat_min=best['h'],delta_calm=best['d']),period=best['k']),indent=2))
