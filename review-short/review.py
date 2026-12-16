import numpy as np,pandas as pd,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from frozen.reference.baselines import ThresholdGuardedPeriodicSampler
base=root/'results/short-batch-1215145844'
windows=pd.read_csv(base/'window-minima.csv')
out=[]
for case in ['a','b1','b2','b3']:
 d=base.parent/('short-1215145844-'+case)
 db=pd.read_json(d/'db.json',precise_float=True)
 events=[json.loads(s) for s in (d/'send.jsonl').read_text().splitlines()]
 def ids(m):return sorted(db.idx[db.method==m])
 full=db[db.method=='full'].sort_values('idx')
 t=full.obs.to_numpy();t=t-t[0];x=full.val.to_numpy()
 ix=np.arange(100,len(t)); near=ix[abs(x[ix]-800000)<=80000]
 w=windows[windows.case==case]
 late=[i for a in events if a.get('method')=='tel' for i in a['ids'] if i<a['idx']]
 for m in ['guard','tel','no-late','guard4','guard6']:
  if m in ('guard','tel'): k=ids(m)
  elif m=='no-late':k=sorted(set(ids('tel'))-set(late))
  else:k=list(ThresholdGuardedPeriodicSampler(800000,'lower',int(m[-1])).sample_stream(pd.Series(x))['index'])
  y=np.interp(t,t[k],x[k])
  sm=100*abs(x-y)/(.5*(abs(x)+abs(y))+1e-6)
  er=100*abs(x-y)/x
  def err(rows):return er[rows.full_min_index].mean() if len(rows) else None
  packets=[a for a in events if a.get('method')==m and a['idx']>=100]
  if m in ('tel','guard'): assert np.allclose(er[w.full_min_index],100*w['error_'+m])
  out.append(dict(case=case,method=m,n=sum(i>=100 for i in k),packets=len(packets) or None,body=sum(a['size'] for a in packets) or None,near=sm[near].mean(),overall=sm[ix].mean(),minerr=err(w),short=err(w[w.kind=='short']),sustained=err(w[w.kind=='sustained']),exact=sum(i in k for i in w.full_min_index),windows=len(w)))
a=pd.DataFrame(out)
print(a.round(3).to_string(index=False));print(a[a.case!='a'].groupby('method').mean(numeric_only=True).round(3).to_string())
a.to_csv(root/'review-short/diagnostics.csv',index=False)
