"""Default offline check. --run executes the nine supplementary cost runs."""
import sys,os,json,csv,hashlib,subprocess as sp,time,shutil,tempfile,fcntl
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
if not __debug__: raise RuntimeError('assertions required')
if sys.argv[1:] not in ([],['--run']): raise SystemExit('only --run or no args')
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines()]
def save(p,x):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(x,indent=2))
    tmp.replace(p)
def call(name,arg,log):
    sp.run([sys.executable,'-B','short/'+name+'.py',str(arg)],stdout=log,stderr=sp.STDOUT,check=True,timeout=360)
def audit(d,log):
    for n in ['audit','visibility','resources']:call(n,d,log)
    r=read(d/'resources.json')
    assert 'steady' in r and all(x=='Succeeded' for x in read(d/'jobs.json').values())
    return r
assert sha('short/candidate.json')==sha('pilot/candidate.json')=='ebe81a9adfbb188643f3ff4af5646f6e5a54da5d49e3e096e51c29be37cfb705'
os.environ.setdefault('KUBECTL',str(Path.home()/'.minikube/cache/linux/amd64/v1.32.0/kubectl'))
stamp=time.strftime('%m%d%H%M%S')
queue=[]
for i,order in enumerate([['full','guard','tel'],['guard','tel','full'],['tel','full','guard']],1):
    b=f'b{i}'
    src=Path('results/short-1215145844-'+b)
    pts=[a['point'] for a in lines(src/'send.jsonl') if 'point' in a]
    assert len(pts)==800 and [p[0] for p in pts]==list(range(800))
    assert all(read(src/'config.json')[k]==v for k,v in read('short/candidate.json').items())
    for m in order:
        queue.append(dict(case=b,run=f'short-{stamp}-m{i}{m[0]}',mode='replay',source=str(src),n=800,methods=[m],source_sha=sha(src/'send.jsonl')))
sp.run(['sha256sum','--quiet','-c','supplement/inputs.sha256'],check=True)
if len(sys.argv)==1:
    with tempfile.TemporaryDirectory() as tmp:
        for i in 'fgt':
            src=Path('results/short-1215145844-c1'+i)
            d=Path(tmp)/i
            shutil.copytree(src,d)
            assert audit(d,sp.DEVNULL)==read(src/'resources.json')
    print('PASS: immutable inputs, nine specs and F/G/T audit on temporary copies')
    sys.exit()
lock=open('results/.mixed-replay.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
dst=Path('results/mixed-cost-'+stamp)
dst.mkdir()
print(dst,flush=True)
save(dst/'specs.json',queue)
state=dict(pid=os.getpid(),done=[],status='running')
rows=[]
try:
    for item in queue:
        state['current']=item['run']
        save(dst/'status.json',state)
        d=Path('results')/item['run']
        src=Path(item['source'])
        m=item['methods'][0]
        spec=dst/(item['run']+'.json')
        save(spec,item)
        with (dst/(d.name+'.log')).open('w') as log:
            call('run',spec,log)
            r=audit(d,log)
        def keys(path):
            return [(a['idx'],a['ids']) for a in lines(path/'send.jsonl') if a.get('method')==m]
        assert keys(src)==keys(d)
        assert read(d/'source-points.json')==[a['point'] for a in lines(src/'send.jsonl') if 'point' in a]
        size,=read(d/'db-sizes.json')
        for window in ['full','steady']:
            v=r if window=='full' else r['steady']
            rec=dict(run=d.name,case=item['case'],method=m,window=window)
            for k in ('inputs','body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms','sender_maxrss_kib','receiver_maxrss_kib'):
                rec[k]=v.get(k)
            rec['stored']=sum(len(ids) for j,ids in keys(d) if window=='full' or j>=100)
            rec['logical_bytes_full_only']=size['logical_row_bytes'] if window=='full' else None
            rows.append(rec)
        with (dst/'resources.csv').open('w') as f:
            w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
        state['done'].append(d.name)
        print('PASS',d,flush=True)
    state['status']='complete'
except BaseException as e:
    state.update(status='failed',error=str(e))
    raise
finally:save(dst/'status.json',state)
