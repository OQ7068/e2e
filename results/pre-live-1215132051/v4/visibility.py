"""Independent check of first-visible timestamps, triggering events and causal histories."""
from pathlib import Path
import sys,json,statistics
out=Path(sys.argv[1])
def lines(f): return [json.loads(l) for l in (out/f).read_text().splitlines()]
cfg=json.loads((out/'config.json').read_text())
rows=lines('send.jsonl')
x=[a['point'] for a in rows if 'point' in a]
db=json.loads((out/'db.json').read_text())
watch=lines('watch.jsonl')
vis={(m,i):w['visible'] for w in watch for m,i in w['hits']}
limit=cfg['policy']['sla_limit']
events=[]
if cfg['mode']=='live':
    load=lines('load.jsonl')
    count=int((out/'sink.jsonl').read_text().splitlines()[-1].split()[1])
    assert count==load[-1]['total']
    assert all(t['ue']==load[0]['ue'] for t in load)
if cfg['mode']=='replay':
    source=json.loads((out/'source-points.json').read_text())
    assert [p[2] for p in x]==[p[2] for p in source]
for m in cfg['methods']:
    data={r['idx']:r for r in db if r['method']==m}
    last=-1
    for w in watch:
        new=[i for method,i in w['hits'] if method==m]
        if new:
            last=max(last,*new)
            assert data[last]['obs']<=w['visible']
    for i,t,v in x:
        if i<cfg['policy']['warmup_points'] or (x[i-1][2]<=limit)==(v<=limit):continue
        hit=vis[m,i]
        newest=max(j for j in data if vis[m,j]<=hit)
        events.append(dict(method=m,idx=i,edge='onset' if v<=limit else 'recovery',observed=t,
                           visible=hit,latency_ms=(hit-t)/1e6,latest_at_first_hit=newest,
                           before_next=(i==len(x)-1 or hit<x[i+1][1])))
print(len(events),'edges across policies, visible before next:',sum(e['before_next'] for e in events))
(out/'edges.json').write_text(json.dumps(events,indent=2))
