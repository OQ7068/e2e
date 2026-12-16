"""Sequential point and pre-encoded block replays on the existing experiment cluster."""
import os,sys,json,time,subprocess as sp,base64,secrets,hashlib,shutil
from pathlib import Path
from common import R,SRC,read,save,sha,points,lines
sys.path.insert(0,str(R/'short'))
from cluster import job,ready,k,podinfo
from path import discover,counters
from csmon import prepare,decode_wire,RAW
os.environ['PYTHONPATH']=str(R/'short')
out=Path(sys.argv[1])
assert os.environ.get('KUBECTL') and not os.environ.get('PILOT_SHORT')
assert not (out/'network-status.json').exists()
stamp=out.name.split('-')[-1]
srcsha=sha(SRC/'send.jsonl')
status=dict(state='running',done=[])
def save_status():save(out/'network-status.json',status)
save_status()
def invoke(args,log,timeout):
    with log.open('w') as f:
        sp.run([sys.executable,'-B',*map(str,args)],stdout=f,stderr=sp.STDOUT,check=True,timeout=timeout)
try:
    settings=read('mini/settings.json')['b1']
    for m in ['fixed','sdt']:
        d=out/m
        spec=out/(m+'.json')
        save(spec,dict(run='short-'+stamp+'-s1'+m[0],out=str(d),mode='replay',case='b1',source=str(SRC),
                       source_sha=srcsha,n=800,methods=[m],setting=settings[m]))
        status['current']=m;save_status()
        invoke(['section63/point_runner.py',spec],out/(m+'-run.log'),360)
        invoke(['section63/point_resources.py',d],out/(m+'-resources.log'),120)
        invoke(['section63/point_check.py',d,m],out/(m+'-check.log'),120)
        status['done'].append(m);save_status()
    status['current']='csmon';save_status()
    p=discover()
    assert p==read('results/direction-20261215-131221/identity.json')
    assert '2895-in' in counters(p['open5gs-upf1']['ip'])
    msgs,scale,encoded=prepare()
    pts=points()
    messages=[(i,pts[i][1]-pts[0][1],base64.b64encode(body).decode()) for i,body in msgs]
    run='short-'+stamp+'-cs'
    d=out/'csmon';d.mkdir()
    token=secrets.token_hex(16)
    start=time.time_ns()+int(18e9);until=start+int(204e9)
    names=[]
    try:
        job(run+'-recv',Path('section63/block_worker.py').read_text(),dict(token=token,until=until),265,pg=True)
        names.append('recv')
        ip=ready(run+'-recv')
        cfg=dict(token=token,ip=ip,start=start,cut_offset=pts[100][1]-pts[0][1],messages=messages)
        job(run+'-send',Path('section63/block_sender.py').read_text(),cfg,265)
        names.append('send')
        ready(run+'-send')
        assert start-time.time_ns()>1e9,'setup too slow'
        time.sleep(max(0,(until-time.time_ns())/1e9)+2)
        assert p==discover()
    finally:
        for _ in range(15):
            if all(podinfo(run+'-'+n).get('phase') in ('Succeeded','Failed') for n in names):break
            time.sleep(.5)
        jobs={}
        for n in names:
            jobs[n]=podinfo(run+'-'+n).get('phase')
            raw=k('logs','job/'+run+'-'+n)
            (d/(n+'.jsonl')).write_text('\n'.join(x for x in raw.splitlines() if x!='READY')+'\n')
        save(d/'jobs.json',jobs)
    assert jobs==dict(recv='Succeeded',send='Succeeded') or all(v=='Succeeded' for v in jobs.values())
    send=lines(d/'send.jsonl');recv=lines(d/'recv.jsonl')
    saved=recv[-1]['snapshot']
    got=[(i,base64.b64decode(b)) for i,b in saved]
    assert got==msgs
    assert [r['seq'] for r in send if 'seq' in r]==[i for i,b in msgs]
    assert [r['seq'] for r in recv if 'seq' in r]==[i for i,b in msgs]
    decoded=decode_wire([b for i,b in got])
    assert len(decoded)==700
    jitter=max(abs(r['released']-start-(pts[r['seq']][1]-pts[0][1])) for r in send if 'seq' in r)
    assert jitter<250000000
    boundary=next(r for r in send if 'steady' in r)
    assert max(r['ack'] for r in recv if r.get('seq',999)<100)<boundary['steady']
    full=dict(body_bytes=sum(len(b) for i,b in got),sender_eth0_tx=send[-1]['tx']-send[0]['tx'],
              sender_cpu_ms=(send[-1]['cpu']-send[0]['cpu'])/1e6,
              receiver_cpu_ms=(recv[-1]['cpu']-recv[0]['cpu'])/1e6,requests=len(got),rows=len(got))
    steady=dict(body_bytes=sum(len(b) for i,b in got if i>=100),encoded_payload_bytes=encoded,
                sender_eth0_tx=send[-1]['tx']-boundary['tx'],sender_cpu_ms=(send[-1]['cpu']-boundary['cpu'])/1e6,
                requests=sum(i>=100 for i,b in got),rows=sum(i>=100 for i,b in got))
    last=max(r['cpu'] for r in recv if r.get('seq',999)<100)
    steady['receiver_cpu_ms']=(recv[-1]['cpu']-last)/1e6
    save(d/'resources.json',dict(method='csmon',scale=scale,seed=42,factor=10,max_jitter_ms=jitter/1e6,
        full=full,steady=steady,empty_sizes=recv[0]['empty'],loaded_sizes=recv[-1]['sizes'],
        logical_bytes=recv[-1]['logical'],steady_logical_bytes=recv[-1]['steady_logical'],
        sender_maxrss_kib=send[-1]['rss'],receiver_maxrss_kib=recv[-1]['rss'],
        measurement='pre-encoded blocks; sender CPU excludes encoding; temporary bytea table; metadata timestamps, scale and seed transmitted'))
    status['done'].append('csmon');status.update(state='complete',current=None);save_status()
except BaseException as e:
    status.update(state='failed',error=repr(e));save_status()
    raise
