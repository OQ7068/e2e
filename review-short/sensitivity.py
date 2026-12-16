"""Exploratory only: deterministic fractional intervals, and random historical replacements."""
import json, pandas as pd,numpy as np
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'results'
w=pd.read_csv(root/'short-batch-1215145844/window-minima.csv')
rows=[]
for case in ['a','b1','b2','b3']:
 d=root/('short-1215145844-'+case)
 db=json.loads((d/'db.json').read_text())
 full=sorted((p['idx'],p['obs'],p['val']) for p in db if p['method']=='full')
 t=np.array([p[1] for p in full]);t=t-t[0]; x=np.array([p[2] for p in full])
 assert [p[0] for p in full]==list(range(len(x)))
 tel={p['idx'] for p in db if p['method']=='tel'}
 assert all(full[p['idx']][1:]==(p['obs'],p['val']) for p in db)
 delayed=[e for e in json.loads((d/'episodes.json').read_text())['episodes'] if e['delay_steps']>0]
 live=tel-{e['idx'] for e in delayed}
 mask=(np.arange(len(t))>=100)&(abs(x-800000)<=80000)
 wi=w[w.case==case]; ii=wi.full_min_index.to_numpy()
 def evaluate(k,label,phase):
    ix=sorted(k)
    y=np.interp(t,t[ix],x[ix])
    er=100*abs(y[ii]-x[ii])/x[ii]
    sm=100*abs(y-x)/(.5*(abs(y)+abs(x))+1e-6)
    rows.append(dict(case=case,label=label,phase=phase,n=sum(i>=100 for i in ix),near=sm[mask].mean(),overall=sm[100:].mean(),minima=er.mean(),exact=len(k&set(ii)),short_exact=len(k&set(ii[wi.kind=='short']))))
 evaluate(tel,'tel',0)
 evaluate(live,'immediate',0)
 for phase in range(3):
    k={0};last=0
    for i in range(1,len(x)):
        if (x[i]<=800000)!=(x[i-1]<=800000) or i-last>=[4,4,5][(len(k)-1+phase)%3]:
            k.add(i);last=i
    evaluate(k,'445',phase)
 pools=[sorted(set(range(e['begin'],e['end']))-live) for e in delayed]
 rng=np.random.default_rng(1234)
 for j in range(1000):
    k=live|{int(rng.choice(pool)) for pool in pools}
    assert len(k)==len(tel)
    evaluate(k,'random',j)
a=pd.DataFrame(rows)
a.to_csv(Path(__file__).with_name('sensitivity.csv'),index=False)
print(a.groupby(['case','label']).mean().round(3).to_string())
print(a[a.case!='a'].groupby('label').mean(numeric_only=True).round(3).to_string())
