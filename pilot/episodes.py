"""Per-episode as-of snapshots. Separate actual batch effect from marker removal."""
import sys,json
from pathlib import Path
import pandas as pd
import numpy as np
sys.path.insert(0,str(Path.cwd()))
from frozen.reference.pearl import PEARLSampler

out=Path(sys.argv[1])
cfg=json.loads((out/'config.json').read_text())
def lines(f):return list(map(json.loads,(out/f).read_text().splitlines()))
points=[r['point'] for r in lines('send.jsonl') if 'point' in r]
t=np.array([p[1] for p in points],dtype='int64')
t=t-t[0]
x=np.array([p[2] for p in points])
db={r['idx']:r['val'] for r in json.loads((out/'db.json').read_text()) if r['method']=='tel'}
seen={i:w['visible'] for w in lines('watch.jsonl') for m,i in w['hits'] if m=='tel'}
model=PEARLSampler(cfg['policy'])
frame=model.sample_stream(pd.Series(x))
exports=dict(zip(frame['index'],frame['export_index']))
start=None
episodes=[]
commits={e:(i,sent) for i,e,sent in model.marker_commits}
for row in model.controller_trace:
    j=row['index']
    if row['started']:start=j
    if not row['ended'] or j not in commits:continue
    assert start is not None
    i,sent=commits[j]
    entry=dict(begin=start,end=j,idx=i,already_exported=sent,delay_steps=exports[i]-i,
               duration_ms=(t[j]-t[start])/1e6)
    if exports[i]>i:
        assert i in db and j in db and seen[i]==seen[j]
        mask=np.arange(start,j+1)
        def smape(keys):
            ids=sorted(keys)
            if not ids: return None
            y=np.interp(t[mask],t[ids],[db[a] for a in ids])
            return float(100*np.mean(abs(x[mask]-y)/((abs(x[mask])+abs(y))*.5+1e-6)))
        before=[a for a in db if seen[a]<seen[i]]
        after=[a for a in db if seen[a]<=seen[i]]
        entry.update(first_hit_ns=seen[i],before_hit=smape(before),after_hit=smape(after),
                     after_without_marker=smape(set(after)-{i}),same_poll_new_indices=sorted(set(after)-set(before)))
    episodes.append(entry)
    start=None
result=dict(episodes=episodes,open_at_cutoff=bool(model.b_i))
(out/'episodes.json').write_text(json.dumps(result,indent=2))
print(len(episodes),'closures',sum(e['delay_steps']>0 for e in episodes),'delayed',result['open_at_cutoff'])
