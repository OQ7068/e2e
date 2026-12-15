import json,sys,hashlib
from pathlib import Path
import numpy as np,pandas as pd
sys.path.insert(0,str(Path.cwd()))
from frozen.reference.pearl import PEARLSampler
from frozen.reference.baselines import ThresholdGuardedPeriodicSampler

def audit(out):
    def read(name):return json.loads((out/(name+'.json')).read_text())
    def lines(name):return [json.loads(l) for l in (out/(name+'.jsonl')).read_text().splitlines()]
    cfg=read('config')
    sends=lines('send')
    pts=[v['point'] for v in sends if 'point' in v]
    assert len(pts)==cfg['n'] and 'done' in sends[-1]
    assert not any(set(x).intersection(['drop','rejected','error']) for x in sends)
    times=np.array([t for i,t,v in pts],dtype='int64')
    assert (np.diff(times)>0).all()
    x=pd.Series([p[2] for p in pts])
    policy=cfg['policy']
    limit=policy['sla_limit']
    cut=policy['warmup_points']
    inside=(x<=limit).to_numpy()
    edges=np.where(inside[1:]!=inside[:-1])[0]+1
    edges=edges[edges>=cut]
    near=np.where((abs(x-limit)<=.1*limit)&(x.index>=cut))[0]
    sampler=PEARLSampler(policy)
    tel=sampler.sample_stream(x)
    guard=ThresholdGuardedPeriodicSampler(limit,'lower',cfg['period']).sample_stream(x)
    expected={'full':{i:i for i in range(len(x))},'guard':{i:i for i in guard['index']},
              'tel':dict(zip(tel['index'],tel.export_index))}
    visible={}
    for w in lines('watch'):
        for m,i in w['hits']:
            assert (m,i) not in visible
            visible[m,i]=w['visible']
    def stats(vals):
        return dict(n=len(vals),**(dict(zip(['p50','p95','max'],np.round(np.percentile(vals,[50,95,100]),4))) if len(vals) else {}))
    summary=dict(run=cfg['run'],inputs=len(x),warmup_s=(times[cut-1]-cfg['start'])/1e9,near=len(near),
                 interval_ms=stats(np.diff(times)/1e6),crossings=len(edges),methods={},
                 input_hash=hashlib.sha256(json.dumps(pts).encode()).hexdigest())
    db=read('db')
    assert len(db)==len(visible)==sum(len(expected[m]) for m in cfg['methods'])
    for m in cfg['methods']:
        packets=[a for a in sends if a.get('method')==m]
        exp=expected[m]
        records={a['idx']:a for a in db if a['method']==m}
        events={i:a for a in packets for i in a['ids']}
        assert {i:a['idx'] for i,a in events.items()}==exp and records.keys()==exp.keys()
        assert all(a['new']==len(a['ids']) and a['attempt']==0 for a in packets)
        for i,row in records.items():
            a=events[i]
            assert [i,row['obs'],row['val']]==pts[i] and row['received']==a['rx']
            assert row['obs']<=a['dec']<=a['sent']<=a['rx']<=a['ack']<=a['reply']
            assert visible[m,i]>=a['rx'] and row['stream']==cfg['stream']
        keep=[i for i in exp if i>=cut]
        scored=[a for a in packets if a['idx']>=cut]
        late=[i for i in keep if exp[i]>i]
        inst=[i for i in keep if exp[i]==i]
        def err(mask,skip=()):
            ix=sorted(set(records).difference(skip))
            y=np.interp((times-times[0])[mask],(times-times[0])[ix],[records[i]['val'] for i in ix])
            v=x.to_numpy()[mask]
            return round(float(np.mean(abs(v-y)/((abs(v)+abs(y))/2+1e-6))*100),5) if len(v) else None
        def lag(indices):
            return stats([(visible[m,i]-times[i])/1e6 for i in indices])
        def case(i):
            e=exp[i]
            history=[j for j in exp if j<i and exp[j]<=e]
            mask=list(range(max(history),e+1))
            return dict(idx=i,export=e,wait_ms=(events[i]['dec']-times[i])/1e6,
                        visible_ms=(visible[m,i]-times[i])/1e6,window=[mask[0],e],
                        smape_with=err(mask),smape_without=err(mask,[i]))
        summary['methods'][m]=dict(stored=len(records),post_warmup=len(keep),cr=100*(1-len(keep)/(len(x)-cut)),
                   body_bytes=sum(a['size'] for a in scored),delayed=[case(i) for i in late],
                   onset_ms=lag([i for i in edges if inside[i]]),recovery_ms=lag([i for i in edges if not inside[i]]),
                   immediate_ms=lag(inst),late_ms=lag(late),near_smape=err(near),near_no_late=err(near,late),
                   decision_to_ack_ms=stats([(a['ack']-a['dec'])/1e6 for a in scored]),
                   decision_to_visible_ms=stats([(visible[m,i]-events[i]['dec'])/1e6 for i in keep]),
                   queue_and_encoding_ms=stats([(a['sent']-a['dec'])/1e6 for a in scored]))
    return summary
if __name__=='__main__':
    out=Path(sys.argv[1])
    data=audit(out)
    (out/'audit.json').write_text(json.dumps(data,indent=2))
    print(json.dumps(data,indent=2))
