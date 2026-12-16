import sys,json,ast,time,random,platform,gc,os,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent
C=R.parent/'comnet'
sys.path[:0]=[str(R),str(C/'reference')]
from retention import Point,Full,Guarded,TelSift
from adapters import extra
cfg=json.loads((R/'short/candidate.json').read_text())['policy']
def make(m,args):
    if m in extra:return extra[m](*args)
    return {'full':Full,'guard':lambda:Guarded(cfg,5),'tel':lambda:TelSift(cfg)}[m]()
def load(case):
    d=R/'results'/('short-1215145844-'+case)
    logs=list(map(json.loads,(d/'send.jsonl').read_text().splitlines()))
    return [Point(*a['point']) for a in logs if 'point' in a],logs,json.loads((d/'config.json').read_text())
def rss():
    return int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024
def memory(m):
    args=json.loads((D/'settings.json').read_text())['b1'][m]
    with (R/'results/short-1215145844-b1/send.jsonl').open() as f:
        pts=[Point(*a['point']) for a in map(json.loads,f) if 'point' in a]
    gc.collect()
    states=[]
    base=rss()
    for n in (100,500,1000,2000,5000):
        for j in range(len(states),n):
            obj=make(m,args)
            stop=200+j%601
            for p in pts[100 if m in extra else 0:stop]:
                obj.observe(Point(p.index+0,p.timestamp_ns+1,p.value+0.))
            states.append(obj)
        print(m,n,rss()-base)
if __name__=='__main__' and len(sys.argv)>1:
    memory(sys.argv[1])
    sys.exit()
import numpy as np,pandas as pd
import baselines as ref
def import_defs(file,keys):
    tree=ast.parse((C/'revision_episode'/file).read_text())
    tree.body=[n for n in tree.body if getattr(n,'name','') in keys or
               isinstance(n,ast.Assign) and n.targets[0].id in keys]
    exec(compile(tree,file,'exec'),globals())
from struct import Struct
from baselines import KalmanSparsityFilter,HardThresholdingPursuit
import_defs('reviewer_csmon.py',{'SIZE','BLOCK','POINT_SIZE','FACTORS','haar','BASIS','encode'})
import_defs('reviewer_baselines.py',{'sdt'})
def grids(x):
    scale=max(np.ptp(np.quantile(x,[.1,.9])),8000)
    cap=max(np.quantile(abs(x),.99),1e-12)
    rel=abs(np.diff(x))/np.maximum(abs(x[:-1]),1e-6)
    return dict(fixed=range(1,41),sdt=np.r_[0.,scale*np.geomspace(.0001,4,51)],
        dmp=np.unique(np.r_[np.geomspace(.0001,3,51),np.linspace(.04,.08,41)]),
        perf=np.geomspace(.005,5,51),chg=np.unique(np.r_[0.,np.quantile(rel,np.linspace(0,1,101)),np.geomspace(.001,2,60)]),
        adap=[(i,cap*f) for f in (1,1.5,2,4) for i in range(1,61)])
def events(obj,pts):
    return {p.index:[q.index for q in out] for p in pts if (out:=obj.observe(p))}
def check(m,args,x,e):
    if m=='chg':
        last=0
        ids=[0]
        for i in range(1,len(x)):
            if (x[i]<=800000)!=(x[i-1]<=800000) or i-last>=30 or abs(x[i]-x[last])>=args[0]*max(abs(x[last]),1e-6):
                ids.append(i);last=i
        assert ids==[j-100 for j in e]
        return
    if m=='sdt': f=sdt(x,args[0])
    else:
        obj={'fixed':lambda:ref.FixedSampler(*args),'adap':lambda:ref.AdapPFSampler(1,args[0],0.,.8,args[1]),
             'dmp':lambda:ref.MPSSampler(5,1,120,args[0]),'perf':lambda:ref.NOMSSampler(args[0],1,90)}[m]()
        f=obj.sample_stream(pd.Series(x))
    expected=dict(zip(f['index'],f.get('export_index',f['index'])))
    actual={i-100:j-100 for j,ids in e.items() for i in ids}
    actual.setdefault(len(x)-1,len(x)-1)
    assert expected==actual,m
def sm(x,y):return 100*np.mean(abs(x-y)/((abs(x)+abs(y))/2+1e-6))
def bench():
    rows=[];blocks=[];settings={};runs={};times=[];schedules={}
    windows=pd.read_csv(R/'results/short-batch-1215145844/window-minima.csv')
    for case in ('a','b1','b2','b3'):
        pts,logs,c=load(case)
        assert c['policy']==cfg and [p.index for p in pts]==list(range(c['n']))
        x=np.array([p.value for p in pts])
        t=np.array([p.timestamp_ns for p in pts]);t-=t[0]
        k=np.arange(100,len(x)); near=k[abs(x[k]-800000)<=80000]
        edge=k[(x[k]<=800000)!=(x[k-1]<=800000)]
        valley=windows.loc[windows.case==case,'full_min_index'].to_numpy(int)
        args=settings[case]={'full':[],'guard':[],'tel':[]}
        schedules[case]={}
        for m,grid in grids(x[:100]).items():
            def loss(a):
                obj=make(m,a)
                return abs(sum(len(obj.observe(p)) for p in pts[:100])-20)
            args[m]=min((v if isinstance(v,tuple) else (v,) for v in grid),key=loss)
        for m,a in args.items():
            obj=make(m,a)
            if m in extra:
                e=events(obj,pts[100:])
                check(m,a,x[100:],e)
                e.update({i:[i] for i in range(100)})
            else:
                e=events(obj,pts)
                assert e=={p['idx']:p['ids'] for p in logs if p.get('method')==m}
            schedules[case][m]=e
            runs[case,m]=(a,pts)
            release={i:j for j,ids in e.items() for i in ids}
            assert len(release)==sum(map(len,e.values())) and all(i<=j for i,j in release.items())
            ids=sorted(release)
            y=np.interp(t,t[ids],x[ids])
            latest=np.maximum.accumulate([max(e.get(i,[-1])) for i in range(len(x))])
            def size(j):
                return len(json.dumps([c['run'],m.ljust(5),c['stream'],[pts[i] for i in e[j]]],separators=(',',':')).encode())
            sizes=[size(j) for j in e if j>=100]
            late=[j-i for i,j in release.items() if j>=100 and j>i]
            rows.append(dict(case=case,method=m,n=len(k),records=sum(j>=100 for j in release.values()),
                requests=len(sizes),body=sum(sizes),near=sm(x[near],y[near]),overall=sm(x[k],y[k]),
                causal=sm(x[k],x[latest[k]]),minimum=100*np.mean(abs(y[valley]/x[valley]-1)),
                edges=len(edge),instant=sum(release.get(i)==i for i in edge),late=len(late),max_wait=max(late,default=0)))
        scale=max(np.quantile(abs(x[:100]),.99),1e-12)
        for seed in (42,43,44):
            def loss(f):return abs(encode(x[:100],f,scale,seed)[2][:,1].sum()/2400-.2)
            factor=min(FACTORS,key=loss)
            y,z,b=encode(x[k],factor,scale,seed)
            blocks.append(dict(case=case,seed=seed,factor=factor,blocks=len(b),payload=b[:,1].sum(),reference=len(k)*24,
                near=sm(x[near],y[near-100]),overall=sm(x[k],y),causal=sm(x[k],z)))
    (D/'settings.json').write_text(json.dumps(settings,indent=2))
    (D/'schedule.json').write_text(json.dumps(schedules,sort_keys=True))
    df=pd.DataFrame(rows)
    df['cr']=100*(1-df.records/df.n)
    df['diff_pp']=df.cr-df.case.map(df[df.method=='tel'].set_index('case').cr)
    df.to_csv(D/'quality.csv',index=False)
    pd.DataFrame(blocks).to_csv(D/'blocks.csv',index=False)
    rng=random.Random(42)
    for rep in range(10):
        order=list(args)
        rng.shuffle(order)
        for m in order:
            batch=[]
            for case in settings:
                a,pts=runs[case,m]
                for _ in range(15):
                    obj=make(m,a)
                    if m not in extra: events(obj,pts[:100])
                    batch.append((obj,pts[100:]))
            begin=time.process_time_ns()
            for obj,points in batch:
                for p in points: obj.observe(p)
            elapsed=time.process_time_ns()-begin
            if rep: times.append(dict(rep=rep,method=m,us=elapsed/36000000))
    pd.DataFrame(times).to_csv(D/'cpu.csv',index=False)
    print(df[df.case!='a'].groupby('method').mean(numeric_only=True).round(3).to_string())
    print(pd.DataFrame(times).groupby('method').median())
    mem=[]
    for rep in range(3):
        for m in args:
            for line in subprocess.check_output([sys.executable,'-B',__file__,m],text=True).splitlines():
                name,n,delta=line.split()
                mem.append(dict(rep=rep,method=name,n=int(n),delta_kib=int(delta)))
    pd.DataFrame(mem).to_csv(D/'memory.csv',index=False)
if __name__=='__main__':bench()
