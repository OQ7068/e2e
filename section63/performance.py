"""Local eight-stream scalar benchmark. No network or disk in the timed region."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,time,random,gc,statistics,platform
from pathlib import Path
from common import R,points,read,table,save
sys.path[:0]=[str(R),str(R/'mini')]
from retention import Point,Full,Guarded,TelSift
from adapters import extra
from csmon import encode_wire,decode_wire
cfg=read(R/'short/candidate.json');settings=read(R/'mini/settings.json')['b1']
pts=points();origin=pts[0][1];period=pts[-1][1]-origin+250000000
inputs=[Point(i,origin+(i//len(pts))*period+pts[i%len(pts)][1]-origin,pts[i%len(pts)][2]) for i in range(5000)]
assert all(a.timestamp_ns<b.timestamp_ns for a,b in zip(inputs,inputs[1:]))
methods=['full','fixed','sdt','adap','dmp','perf','tel','guard']
def create(m):
    if m in extra:return extra[m](*settings[m])
    return {'full':Full,'guard':lambda:Guarded(cfg['policy'],cfg['period']),
            'tel':lambda:TelSift(cfg['policy'])}[m]()
def once(m):
    states=[create(m) for _ in range(8)]
    # Round-robin across eight independent states. Added baselines start after the 100-point prefix.
    was=gc.isenabled();gc.disable()
    cpu=time.process_time_ns();wall=time.perf_counter_ns()
    count=0
    for p in inputs:
        if m in extra and p.index<100:
            count+=8
        else:
            for state in states:count+=len(state.observe(p))
    wall=time.perf_counter_ns()-wall;cpu=time.process_time_ns()-cpu
    if was:gc.enable()
    return dict(observations=40000,outputs=count,wall_s=wall/1e9,cpu_s=cpu/1e9,
                obs_per_s=40000e9/wall,us_per_obs=wall/40000/1000,cpu_pct=100*cpu/wall)
def main(out):
    out=Path(out);rows=[];rng=random.Random(42)
    for m in methods:once(m)
    for rep in range(1,6):
        order=methods.copy();rng.shuffle(order)
        for pos,m in enumerate(order,1):rows.append(dict(method=m,rep=rep,position=pos,**once(m)))
    table(out/'processing-runs.csv',rows)
    summary=[]
    for m in methods:
        rr=[r for r in rows if r['method']==m];row=dict(method=m,repeats=5)
        for metric in ['observations','outputs','wall_s','cpu_s','obs_per_s','us_per_obs','cpu_pct']:
            v=[r[metric] for r in rr]
            row[metric+'_mean']=statistics.mean(v);row[metric+'_sd']=statistics.stdev(v)
        summary.append(row)
    table(out/'processing-summary.csv',summary)
    # Complete 64-point blocks. The source prefix supplies the already frozen scale.
    scale=max(float(__import__('numpy').quantile(abs(__import__('numpy').array([p[2] for p in pts[:100]])),.99)),1e-12)
    full=pts[:740]
    msgs,_,_=encode_wire(full,scale_override=scale,include_raw=False)
    wire=[b for _,b in msgs]
    decode_wire(wire)
    blocks=[]
    for rep in range(1,6):
        for label,fn in [('encode_with_feedback',lambda:encode_wire(full,scale_override=scale,include_raw=False)),
                         ('decode',lambda:decode_wire(wire))]:
            c=time.process_time_ns();w=time.perf_counter_ns();fn()
            w=time.perf_counter_ns()-w;c=time.process_time_ns()-c
            blocks.append(dict(rep=rep,operation=label,blocks=10,observations=640,
                wall_s=w/1e9,cpu_s=c/1e9,obs_per_s=640e9/w,us_per_obs=w/640/1000,cpu_pct=100*c/w))
    table(out/'csmon-processing-runs.csv',blocks)
    bs=[]
    for op in ['encode_with_feedback','decode']:
        rr=[r for r in blocks if r['operation']==op];v=dict(operation=op,repeats=5)
        for k in ['wall_s','cpu_s','obs_per_s','us_per_obs','cpu_pct']:
            v[k+'_mean']=statistics.mean(r[k] for r in rr);v[k+'_sd']=statistics.stdev(r[k] for r in rr)
        bs.append(v)
    table(out/'csmon-processing-summary.csv',bs)
    save(out/'processing-environment.json',dict(python=sys.version,platform=platform.platform(),
        threads=1,streams=8,points_per_stream=5000,repeats=5,seed=42,
        timing='perf_counter_ns and process_time_ns; GC disabled during scalar timing; input and controllers prebuilt',
        added_methods='first 100 points emitted in full; new controller starts at index 100',
        csmon='10 complete 64-point blocks; encoder includes inline feedback reconstruction and wire packing; decode includes wire parsing'))
if __name__=='__main__':main(sys.argv[1])
