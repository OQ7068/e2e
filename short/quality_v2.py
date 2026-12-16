"""Supplementary quality metrics using actual stored points and visibility times."""
import json,sys,math
from pathlib import Path
import numpy as np
out=Path(sys.argv[1])
def read(n):return json.loads((out/(n+'.json')).read_text())
def lines(n):return [json.loads(v) for v in (out/(n+'.jsonl')).read_text().splitlines()]
cfg=read('config')
assert cfg['mode']=='live'
pts=[r['point'] for r in lines('send') if 'point' in r]
t=np.array([p[1] for p in pts],dtype='int64')
x=np.array([p[2] for p in pts])
origin=int(t[0])
ts=(t-origin)/1e9
relative=(t-cfg['start'])/1e9
db=read('db')
records={m:sorted([r for r in db if r['method']==m],key=lambda r:r['idx']) for m in cfg['methods']}
vis={(m,i):r['visible'] for r in lines('watch') for m,i in r['hits']}
cut=cfg['policy']['warmup_points']
def smape(a,b):
    return float(100*np.mean(abs(a-b)/((abs(a)+abs(b))/2+1e-6))) if len(a) else None
def interp(m,mask):
    rr=records[m]
    return np.interp(ts[mask],[(r['obs']-origin)/1e9 for r in rr],[r['val'] for r in rr])
def score(mask):
    return {m:smape(x[mask],interp(m,mask)) for m in cfg['methods']}
allmask=np.arange(len(x))
steady=allmask[cut:]
methods={}
for m,rr in records.items():
    full=len(x)
    kept=sum(r['idx']>=cut for r in rr)
    online=[]; truth=[]; missing=0
    # Query time is the first visibility upper bound of the corresponding Full point.
    # Only observations at or before the current source point can be current.
    available=sorted(rr,key=lambda r:vis[m,r['idx']])
    pos=0
    latest=-1
    vals={r['idx']:r['val'] for r in rr}
    for i in steady:
        at=vis['full',int(i)]
        while pos<len(available) and vis[m,available[pos]['idx']]<=at:
            latest=max(latest,available[pos]['idx'])
            pos+=1
        if latest<0 or latest>i: missing+=1; continue
        online.append(vals[latest]);truth.append(x[i])
    methods[m]=dict(cr_full_pct=100*(1-len(rr)/full),cr_steady_pct=100*(1-kept/len(steady)),
                    online_smape_pct=smape(np.array(truth),np.array(online)),online_missing=missing,
                    full_smape_pct=score(allmask)[m],steady_smape_pct=score(steady)[m])
guard=methods['guard'];tel=methods['tel']
budget={k:tel[k]-guard[k] for k in ('cr_full_pct','cr_steady_pct')}
budget['within_1pp_steady']=abs(budget['cr_steady_pct'])<=1
windows=[]
if (out/'plan.json').exists():
    windows=read('plan')['windows']
else:
    phases=read('phases')
    t0=-1.
    for dur,pps in phases:
        t1=t0+dur
        if pps<800000/(1028*8):
            a=max(t0,cut*.25);b=min(t1,len(x)*.25)
            if a<b:
                if windows and windows[-1][1]==a: windows[-1][1]=b
                else: windows.append([a,b,'planned_low'])
        t0=t1
rows=[]
for a,b,kind in windows:
    mask=allmask[(relative>=max(a,cut*.25))&(relative<b)]
    if not len(mask):
        rows.append(dict(start_s=a,end_s=b,kind=kind,points=0));continue
    i=int(mask[np.argmin(x[mask])])
    target=x[i]
    errors={m:(float(abs(interp(m,np.array([i]))[0]-target)/max(abs(target),1e-6))
               if target!=0 else None) for m in cfg['methods']}
    rows.append(dict(start_s=a,end_s=b,kind=kind,points=len(mask),full_min_index=i,
                     full_min=target,zero_reference=bool(target==0),absolute_relative_error=errors))
load=lines('load')
sink_text=(out/'sink.jsonl').read_text().splitlines()
sink=json.loads(sink_text[-2])
# The UPF forwards/NATs UE traffic before the sink sees it.
assert set(sink['source_addresses'])=={cfg['upf']}
assert all(r['ue'][0].startswith('10.41.') for r in load)
sent=load[-1]['total']
received=int(sink_text[-1].split()[1])
assert sent==received==sum(sink['source_addresses'].values())
segment_rates=[]
if (out/'plan.json').exists():
    from plan import rate
    plan=read('plan')
    actual=load[-1]['segment_packets']
    for j,seg in enumerate(plan['segments']):
        duration=seg['end']-seg['start']
        planned=sum(rate(seg,g*.05)*.05 for g in range(4020)
                    if seg['start']<=g*.05<seg['end'])
        segment_rates.append(dict(kind=seg['kind'],start_s=seg['start'],end_s=seg['end'],
            planned_grid_packets=planned,sent=actual[j],sent_pps=actual[j]/duration,
            packet_deviation=actual[j]-planned))
else:
    segment_rates=[dict(start_ns=r['start'],end_ns=r['end'],target_pps=r['pps'],
        sent=r['packets'],sent_pps=r['packets']/((r['end']-r['start'])/1e9)) for r in load]
result=dict(run=cfg['run'],methods=methods,budget_tel_minus_guard_pp=budget,windows=rows,
            traffic=dict(sent=sent,received=received,segment_rates=segment_rates,source_addresses=sink['source_addresses'],
                         received_packets_by_second=sink['per_second']),
            online_reference='Full first-visible upper bound, latest visible observation at or before source index')
(out/'quality.json').write_text(json.dumps(result,indent=2,default=lambda v:v.item()))
print('quality',cfg['run'],len(rows),'windows')
