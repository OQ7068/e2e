"""Offline by default. Run only from telsift-e2e."""
from pathlib import Path
import sys,json,hashlib,time,subprocess as sp,os,fcntl,tempfile
D=Path('mini')
src=Path('results/short-1215145844-b1')
def read(p):return json.loads(p.read_text())
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,item):p.write_text(json.dumps(item,indent=2))
assert __debug__ and sys.argv[1:] in ([],['--run'])
sp.run(['sha256sum','--quiet','-c','mini/frozen.sha256'],check=True)
os.environ.setdefault('KUBECTL',str(Path.home()/'.minikube/cache/linux/amd64/v1.32.0/kubectl'))
pts=[x['point'] for x in lines(src/'send.jsonl') if 'point' in x]
settings=read(D/'settings.json')['b1']
schedule=read(D/'schedule.json')['b1']
order=['adap','dmp','perf','chg']
code=Path('retention.py').read_text()+'\n'+(D/'adapters.py').read_text()+'''
class Calibrated:
    def __init__(self,m):
        self.obj=extra[m](*cfg['setting'])
    def observe(self,p):
        return (p,) if p.index<100 else self.obj.observe(p)
'''
sender=Path('short/sender.py').read_text()
assert sender.count('qs={}')==1
code+='\n'+sender.replace('qs={}',"policies.update({m:lambda m=m:Calibrated(m) for m in extra})\nqs={}")
compile(code,'sender','exec')
ns={}
exec(code.split('# Executed after retention.py')[0],ns)
runner=Path('short/run.py').read_text()
for old,new in [("Path('retention.py').read_text()+'\\n'+src('sender')","Path('mini-runtime-sender.py').read_text()"),
                ("duration=cfg['n']*.25","cfg['setting']=spec['setting']\nduration=cfg['n']*.25")]:
    assert runner.count(old)==1
    runner=runner.replace(old,new)
compile(runner,'runner','exec')
for m in order:
    ns['cfg']={'setting':settings[m]}
    obj=ns['Calibrated'](m)
    actual={str(i):[q.index for q in out] for i,t,x in pts if (out:=obj.observe(ns['Point'](i,t,x)))}
    assert actual==schedule[m]
    print(m,len(actual),sum(map(len,actual.values())),flush=True)
if len(sys.argv)==1:sys.exit()
lock=open('results/.mixed-replay.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
stamp=time.strftime('%m%d%H%M%S')
dst=Path('results/mini-'+stamp)
dst.mkdir()
print(dst,flush=True)
save(dst/'order.json',order)
(dst/'sender.py').write_text(code)
runner=runner.replace('mini-runtime-sender.py',str(dst/'sender.py'))
(dst/'runner.py').write_text(runner)
env=dict(os.environ,PYTHONPATH=str(Path('short').resolve()))
summary=[]
for m in order:
    run='short-'+stamp+'-x'+m[0] if m!='chg' else 'short-'+stamp+'-xc'
    spec=dst/(m+'.json')
    save(spec,dict(run=run,case='b1',mode='replay',source=str(src),source_sha=sha(src/'send.jsonl'),
                   n=800,methods=[m],setting=settings[m]))
    d=Path('results',run)
    with (dst/(m+'.log')).open('w') as log:
        for script,arg in [(dst/'runner.py',spec),('short/resources.py',d)]:
            sp.run([sys.executable,'-B',str(script),str(arg)],env=env,stdout=log,stderr=sp.STDOUT,check=True,timeout=360)
    assert read(d/'jobs.json')=={m:'Succeeded','watch':'Succeeded','send':'Succeeded'}
    s=lines(d/'send.jsonl')
    p=[a['point'] for a in s if 'point' in a]
    assert [(i,x) for i,t,x in p]==[(i,x) for i,t,x in pts]
    start=read(d/'config.json')['start']
    jitter=max(abs(t-start-(pts[i][1]-pts[0][1])) for i,t,x in p)
    assert jitter<250000000
    assert not any(set(a)&{'error','rejected','drop'} for a in s)
    packets=[a for a in s if 'ids' in a]
    assert len(packets)==len(schedule[m]) and {str(a['idx']):a['ids'] for a in packets}==schedule[m]
    assert all(a['attempt']==0 and a['new']==len(a['ids']) for a in packets)
    db=read(d/'db.json')
    expected=sorted(i for ids in schedule[m].values() for i in ids)
    assert sorted(a['idx'] for a in db)==expected
    assert all(a['method']==m and [a['idx'],a['obs'],a['val']]==p[a['idx']] for a in db)
    seen=sorted(i for a in lines(d/'watch.jsonl') for name,i in a['hits'] if name==m)
    assert seen==expected
    summary.append(dict(run=run,max_jitter_ms=jitter/1e6,rows=len(db),requests=len(packets),
                        resources=read(d/'resources.json')))
    save(dst/'summary.json',summary)
    print('PASS',run,flush=True)
