"""Reconcile the actual Job output against frozen batch references per stream."""
import sys, json, collections
from pathlib import Path
import pandas as pd
from frozen.reference.pearl import PEARLSampler
from frozen.reference.baselines import ThresholdGuardedPeriodicSampler

out = Path(sys.argv[1])
cfg = json.loads(json.loads((out/'job.json').read_text())['spec']['template']['spec']['containers'][0]['command'][-1])
streams = collections.defaultdict(list)
for row in map(json.loads,(out/'raw.jsonl').read_text().splitlines()):
    for d in row['decisions']:
        k = (row['pod'],d['seid'],d['direction'])
        if d.get('restart'):
            streams[k].append([])
        else:
            streams[k][-1].append(d)
report=[]
for key, segments in sorted(streams.items()):
    for segment, ds in enumerate(segments):
        if not ds:
            continue
        x = pd.Series([d['point'][2] for d in ds])
        ref = PEARLSampler(cfg)
        expected = sorted((e,i,v) for i,v,e in ref.sample_stream(x).itertuples(index=False,name=None))
        guarded = ThresholdGuardedPeriodicSampler(cfg['sla_limit'],'lower',5)
        baseline = [(i,i,v) for i,v in guarded.sample_stream(x).itertuples(index=False,name=None)]
        actual=[[],[],[]]
        commits=[]
        for i,d in enumerate(ds):
            if d['point'][0]!=i:
                raise ValueError('gap')
            for a,output in zip(actual,d['outputs']):
                for p in output:
                    if p[0]>i or p!=ds[p[0]]['point']:
                        raise ValueError('wrong point')
                    a.append((i,p[0],p[2]))
            if d['commit'] is not None:
                commits.append(tuple(d['commit']))
        if actual!=[[(i,i,v) for i,v in enumerate(x)],baseline,expected] or commits!=ref.marker_commits:
            raise ValueError(key,segment,'decision mismatch')
        report.append(dict(stream=key,segment=segment,inputs=len(ds),nonzero=int((x>0).sum()),
                           peak_raw_per_sec=round(x.max(),2),kept=[len(a) for a in actual],
                           deferred=sum(e>i for e,i,v in expected),commits=len(commits),mismatches=0))
if not report:
    raise ValueError('no streams')
print(json.dumps(report,indent=2))
