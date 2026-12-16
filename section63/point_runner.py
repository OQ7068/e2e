"""One isolated formal run. Invoke from the project root via batch.py."""
import sys,json,subprocess as sp,time,secrets,hashlib,os
from pathlib import Path
from cluster import job,ready,k,sql,podinfo
from path import discover,client,counters
ROOT=Path('short')
def src(name): return (ROOT/(name+'.py')).read_text()
def save(name,x): (out/name).write_text(json.dumps(x,indent=2))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
spec=json.loads(Path(sys.argv[1]).read_text())
run=spec['run']
assert run.startswith('short-') and len(run)<=38
out=Path(spec['out'])
out.mkdir()
print(out,flush=True)
mode=spec['mode']
assert mode in ('live','replay')
p=discover()
verified=json.loads(Path('results/direction-20261215-131221/identity.json').read_text())
assert p==verified and '2895-in' in counters(p['open5gs-upf1']['ip']), 'identity/session needs direction verification'
save('identity.json',p)
candidate=json.loads((ROOT/'candidate.json').read_text())
assert sha(ROOT/'candidate.json')==sha('pilot/candidate.json')
cfg=dict(mode=mode,run=run,period=candidate['period'],policy=candidate['policy'],
         step=250000000,n=spec['n'],upf=p['open5gs-upf1']['ip'],seid='2895',
         stream=p['open5gs-upf1']['uid']+'/2895/in',methods=spec['methods'])
if mode=='live':
    if spec['case']=='a':
        phases=json.loads(Path('results/pre-live-1215132051/phases.json').read_text())
        assert sum(d for d,r in phases)==101 and cfg['n']==400
        save('phases.json',phases)
    else:
        plan=json.loads(Path(spec['plan']).read_text())
        save('plan.json',plan)
        assert cfg['n']==800
else:
    source=Path(spec['source'])
    assert sha(source/'send.jsonl')==spec['source_sha']
    trace=[x['point'] for x in map(json.loads,(source/'send.jsonl').read_text().splitlines()) if 'point' in x]
    sc=json.loads((source/'config.json').read_text())
    assert len(trace)==sc['n']==cfg['n'] and (source/'audit.json').is_file()
    assert sc['policy']==cfg['policy'] and sc['period']==cfg['period']
    save('source-points.json',trace)
    cfg.update(trace=[[t-trace[0][1],v] for i,t,v in trace],source_sha=spec['source_sha'],
               original0=trace[0][1],setting=spec['setting'])
duration=cfg['n']*.25
start=time.time_ns()+int(18e9)
cfg.update(start=start,until=start+int((duration+4)*1e9))
token=secrets.token_hex(16)
deadline=int(duration+65)
names=[]
ips={}
load=None
try:
    for m in cfg['methods']+['watch']+(['sink'] if mode=='live' else []):
        js=run+'-'+m
        job(js,src('sink' if m=='sink' else 'dbworker'),dict(run=run,method=m,token=token,
            methods=cfg['methods'],until=cfg['until'],source_start=start-1000000000,stream=cfg['stream']),deadline,pg=m!='sink')
        names.append(m)
    for m in names:
        ip=ready(run+'-'+m)
        if m in cfg['methods']: ips[m]=ip
        elif m=='sink': sink=ip
    cfg['ips']=ips
    save('config.json',cfg)
    job(run+'-send',Path('section63/point_sender.py').read_text(),dict(cfg,token=token),deadline)
    names.append('send')
    ready(run+'-send')
    assert start-time.time_ns()>1e9,'setup too slow'
    if mode=='live':
        if spec['case']=='a':
            code=src('load')
            args=[sink,start-1000000000,phases]
        else:
            code=src('plan')+'\n'+src('mixed_load')
            args=[sink,start-1000000000,plan]
        load=sp.Popen(client(p)+['python:3.10-slim','python','-Bu','-c',code,json.dumps(args)],
                      stdout=(out/'load.jsonl').open('w'),stderr=(out/'load.stderr').open('w'))
    print('running',run,flush=True)
    time.sleep(max(0,(cfg['until']-time.time_ns())/1e9)+2)
    if load: assert load.wait(timeout=10)==0,'traffic source failed'
    assert p==discover(),'identity changed'
except BaseException as exc:
    save('failure.json',dict(type=type(exc).__name__,message=str(exc)))
    raise
finally:
    if load and load.poll() is None:
        load.terminate()
        try: load.wait(timeout=5)
        except sp.TimeoutExpired: load.kill(); load.wait()
    for _ in range(20):
        if all(podinfo(run+'-'+m).get('phase') in ['Succeeded','Failed'] for m in names): break
        time.sleep(.5)
    status={}
    for m in names:
        status[m]=podinfo(run+'-'+m).get('phase')
        try:
            logs=k('logs','job/'+run+'-'+m)
            (out/(m+'.jsonl')).write_text('\n'.join(x for x in logs.splitlines() if x!='READY')+'\n')
        except Exception as exc: (out/(m+'.log-error')).write_text(str(exc))
    save('jobs.json',status)
    records=sql("select coalesce(json_agg(row_to_json(t)),'[]') from (select * from points where run='"+run+"' order by method,idx) t")
    save('db.json',json.loads(records))
    sizes=sql("select coalesce(json_agg(row_to_json(t)),'[]') from (select method,count(*) as rows, sum(pg_column_size(p)) as logical_row_bytes from points p where run='"+run+"' group by method order by method) t")
    save('db-sizes.json',json.loads(sizes))
assert all(v=='Succeeded' for v in status.values()),status
