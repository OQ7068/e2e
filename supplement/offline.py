import json,csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
dst=Path(__file__).resolve().parent
rows=[]; prefixes=[]; cases=[]
for label in ['a','b1','b2','b3']:
    d=dst.parent/'results'/('short-1215145844-'+label)
    cfg=json.loads((d/'config.json').read_text())
    logs=list(map(json.loads,(d/'send.jsonl').read_text().splitlines()))
    pts=[x['point'] for x in logs if 'point' in x]
    for m in ['full','guard','tel']:
        packets=[x for x in logs if x.get('method')==m]
        def size(ids):
            return len(json.dumps([cfg['run'],m.ljust(5),cfg['stream'],[pts[i] for i in ids]],separators=(',',':')).encode())
        assert all(size(p['ids'])==p['size'] for p in packets)
        for n in [100,200,400,600,800]:
            if n>len(pts): continue
            sent=sum(len(p['ids']) for p in packets if p['idx']<n)
            prefixes.append([label,m,n,sent,round(100*(1-sent/n),5)])
        scored=[p for p in packets if p['idx']>=100]
        assert all(p['ids'][-1]==p['idx'] and len(p['ids'])<=2 for p in scored)
        actual=sum(p['size'] for p in scored)
        marginal=sum(p['size']-size([p['idx']]) for p in scored)
        rows.append([label,m,len(scored),sum(len(p['ids']) for p in scored),actual,marginal,actual-marginal])
    for e in json.loads((d/'episodes.json').read_text())['episodes']:
        if e['delay_steps']>0:
            cases.append([label,e['idx'],e['end'],e['delay_steps'],e['after_without_marker'],e['after_hit'],e['after_without_marker']-e['after_hit']])
    if label!='b1':continue
    e=next(e for e in json.loads((d/'episodes.json').read_text())['episodes'] if e['delay_steps']>0)
    t=(np.array([p[1] for p in pts])-cfg['start'])/1e9
    x=np.array([p[2] for p in pts])/1e6
    seen={i:w['visible'] for w in map(json.loads,(d/'watch.jsonl').read_text().splitlines()) for method,i in w['hits'] if method=='tel'}
    j=e['idx']; end=e['end']; at=seen[j]; assert seen[end]==at
    a=max(0,e['begin']-3); b=end
    fig,axes=plt.subplots(2,1,figsize=(8.6,5),sharex=True,layout='constrained')
    for ax,after in zip(axes,[False,True]):
        k=sorted(i for i,v in seen.items() if v<at or (after and v==at))
        ax.plot(t,x,color='#133451',lw=1.7,label='Full observations')
        ax.plot(t,np.interp(t,t[k],x[k]),'--',color='#d2692e',lw=1.7,label='Available reconstruction')
        ax.scatter(t[k],x[k],s=25,color='#d2692e',zorder=3,label='Visible records')
        ax.axhline(.8,color='#657787',ls=':',label='Policy threshold')
        ax.axvline(t[j],color='#169486',alpha=.5)
        ax.set_title(('After' if after else 'Before')+' first query hit for the deferred record',loc='left',fontsize=11)
        ax.set(ylabel='Uplink (Mbit/s)',xlim=(t[a],t[b]),ylim=(min(.8,x[a:b+1].min())-.06,max(.8,x[a:b+1].max())+.06))
        ax.spines[['right','top']].set_visible(False)
    ax.scatter(t[j],x[j],marker='*',s=140,color='#008678',zorder=5)
    axes[0].legend(ncol=4,fontsize=8,loc='lower left',bbox_to_anchor=(0,1.15),frameon=False)
    ax.set_xlabel('Observation time (s)')
    for ext in ['pdf','png']:fig.savefig(dst/('first-B1.'+ext),dpi=170)
    print('first B1',e)
for name,cols,data in [('payload','stream method requests records body_bytes extra_marker_bytes without_marker_bytes',rows),('prefix','stream method n sent cr',prefixes),('effects','stream marker closure steps without with improvement_pp',cases)]:
    with (dst/(name+'.csv')).open('w') as f:
        w=csv.writer(f);w.writerow(cols.split());w.writerows(data)
print('B extra',sum(r[5] for r in rows if r[0]!='a'))
