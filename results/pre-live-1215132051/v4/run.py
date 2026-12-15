import sys,json,subprocess as sp,time,secrets,hashlib,os
from pathlib import Path
from cluster import job,ready,k,sql,podinfo
from path import discover,client
sys.path.insert(0,str(Path.cwd()))
from frozen.reference.config import PEARLConfigBuilder
def src(name): return Path('pilot/'+name+'.py').read_text()
def save(name,x): (out/name).write_text(json.dumps(x,indent=2))
mode=sys.argv[1]
assert mode in ['check','live','replay','fixture']
run='pre-'+mode+'-'+time.strftime('%m%d%H%M%S')
out=Path('results',run)
out.mkdir()
print(out,flush=True)
ips={}
p=discover()
save('identity.json',p)
methods=['tel'] if mode=='check' else ['full','guard','tel']
cfg=dict(mode=mode,run=run,period=5,policy=PEARLConfigBuilder.build_config('throughput',sla_limit=800000.,kappa=.85),
         step=250000000,n=400,upf=p['open5gs-upf1']['ip'],seid='2895',
         stream=p['open5gs-upf1']['uid']+'/2895/in',methods=methods)
phases=[[31,145],[4,130],[4,115],[4,103],[3,95],[3,103],[3,94],[4,130],[2,55],[6,140],
        [4,85],[4,48],[4,67],[5,140],[3,120],[2,104],[2,101],[2,124],[11,145]]
if mode=='live':
    # This pilot is bound to the UE1 and UPF1 session verified by direction test.
    verified=json.loads(Path('results/direction-20261215-131221/identity.json').read_text())
    assert p==verified and '2895-in' in __import__('path').counters(cfg['upf']), 'repeat direction validation after a restart'
    save('phases.json',phases)
if mode=='fixture':
    import csv
    source=Path('frozen/reference/s1_receive_bytes.csv')
    series=list(csv.DictReader(source.open()))[:1200]
    cfg.update(trace=[[i*10000000,float(r['value'])] for i,r in enumerate(series)],methods=['tel'],
               n=len(series),step=10000000,stream='s1-fixture',source_sha=hashlib.sha256(source.read_bytes()).hexdigest())
    cfg['policy'].update(sla_limit=5e6,delta_calm=0.10317382812500003)
    methods=cfg['methods']
if mode=='replay':
    source=Path(sys.argv[2])
    trace=[x['point'] for x in map(json.loads,(source/'send.jsonl').read_text().splitlines()) if 'point' in x]
    sourcecfg=json.loads((source/'config.json').read_text())
    assert len(trace)==sourcecfg['n'] and (source/'audit.json').is_file()
    assert sys.argv[3] in ['full','guard','tel']
    if os.environ.get('PILOT_SHORT')=='1':
        trace=trace[:160]
    save('source-points.json',trace)
    cfg.update(trace=[[t-trace[0][1],v] for i,t,v in trace],methods=[sys.argv[3]],n=len(trace),
               stream=sourcecfg['stream'],period=sourcecfg['period'],policy=sourcecfg['policy'],
               source_sha=hashlib.sha256((source/'send.jsonl').read_bytes()).hexdigest())
    methods=cfg['methods']
    if len(sys.argv)>4: cfg.update(json.loads(Path(sys.argv[4]).read_text()))
if mode=='live' and len(sys.argv)>2:
    cfg.update(json.loads(Path(sys.argv[2]).read_text()))
duration=2 if mode=='check' else cfg['n']*cfg['step']/1e9
start=time.time_ns()+int(14e9)
cfg.update(start=start,until=start+int((duration+4)*1e9))
token=secrets.token_hex(16)
deadline=int(duration+45)
names=[]
load=None
try:
    for m in methods+['watch']+(['sink'] if mode=='live' else []):
        js=run+'-'+m
        job(js,src('sink' if m=='sink' else 'dbworker'),dict(run=run,method=m,token=token,methods=methods,
            until=cfg['until'],stream=cfg['stream']),deadline,pg=m!='sink')
        names.append(m)
    for m in names:
        ip=ready(run+'-'+m)
        if m in methods: ips[m]=ip
        elif m=='sink': sink=ip
    cfg['ips']=ips
    save('config.json',cfg)
    job(run+'-send',Path('retention.py').read_text()+'\n'+src('sender'),dict(cfg,token=token),deadline)
    names.append('send')
    ready(run+'-send')
    assert start-time.time_ns()>1e9,'setup too slow'
    if mode=='live':
        load=sp.Popen(client(p)+['python:3.10-slim','python','-Bu','-c',src('load'),
                      json.dumps([sink,start-1000000000,phases])],stdout=(out/'load.jsonl').open('w'))
    print('running',mode,flush=True)
    time.sleep(max(0,(cfg['until']-time.time_ns())/1e9)+2)
    if load: assert load.wait(timeout=10)==0
    assert p==discover()
finally:
    for _ in range(12):
        if all(podinfo(run+'-'+m).get('phase') in ['Succeeded','Failed'] for m in names):
            break
        time.sleep(.5)
    status={}
    for m in names:
        status[m]=podinfo(run+'-'+m).get('phase')
        logs=k('logs','job/'+run+'-'+m)
        (out/(m+'.jsonl')).write_text('\n'.join(x for x in logs.splitlines() if x!='READY')+'\n')
        print(m,podinfo(run+'-'+m).get('phase'),logs[-100:])
    save('jobs.json',status)
    records=sql("select coalesce(json_agg(row_to_json(t)),'[]') from (select * from points where run='"+run+"' order by method,idx) t")
    save('db.json',json.loads(records))

assert all(v=='Succeeded' for v in status.values()),status
