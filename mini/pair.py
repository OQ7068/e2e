"""Retrospective count matching. Never use these settings for deployment."""
from bench import D,R,load,grids,events,make,sm,np,pd
w=pd.read_csv(R/'results/short-batch-1215145844/window-minima.csv')
rows=[]
for case in ('a','b1','b2','b3'):
    pts,_,_=load(case)
    x=np.array([p.value for p in pts])
    t=np.array([p.timestamp_ns for p in pts]);t-=t[0]
    k=np.arange(100,len(x)); near=k[abs(x[k]-800000)<=80000]
    edge=k[(x[k]<=800000)!=(x[k-1]<=800000)]
    valley=w.loc[w.case==case,'full_min_index'].to_numpy(int)
    def metrics(m,a,r):
        ids=sorted(r)
        y=np.interp(t,t[ids],x[ids])
        z=np.zeros(len(x),int)
        for i,j in r.items():z[j]=max(z[j],i)
        latest=np.maximum.accumulate(z)
        return dict(case=case,method=m,args=str(tuple(map(float,a))),records=len(ids),requests=len(set(r.values())),
            diff_pp=100*(len(ids)-target)/len(k),matched=100*abs(len(ids)-target)<=len(k),
            near=sm(x[near],y[near]),overall=sm(x[k],y[k]),causal=sm(x[k],x[latest[k]]),
            minimum=100*np.mean(abs(y[valley]/x[valley]-1)),edges=len(edge),instant=sum(r.get(i)==i for i in edge))
    tel={i:j for j,v in events(make('tel',[]),pts).items() if j>=100 for i in v}
    target=len(tel)
    rows.append(metrics('tel',[],tel))
    for m,grid in grids(x[:100]).items():
        if m in ("sdt","perf","dmp","chg"):
            grid=np.unique(np.r_[grid,*[grid[:-1]+(grid[1:]-grid[:-1])*j/20 for j in range(1,20)]])
        picks={}
        for v in grid:
            a=v if isinstance(v,tuple) else (v,)
            r={i:j for j,ids in events(make(m,a),pts[100:]).items() for i in ids}
            for name in ([m] if m=='chg' else [m,m+'+guard']):
                if name!=m:r={**r,**{int(i):int(i) for i in edge}}
                if name not in picks or abs(len(r)-target)<abs(len(picks[name][1])-target):picks[name]=(a,r)
        rows.extend(metrics(name,*pick) for name,pick in picks.items())
df=pd.DataFrame(rows)
df.to_csv(D/'paired.csv',index=False)
b=df[(df.case!='a')&df.matched]
print(b.groupby('method').agg({'case':'size','records':'mean','requests':'mean','near':'mean','overall':'mean','causal':'mean','minimum':'mean','instant':'sum'}).round(3).to_string())
