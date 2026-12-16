"""Sequential, fail-closed formal batch. No automatic retries or overwrites."""
import sys,json,time,subprocess as sp,os,hashlib,traceback
from pathlib import Path
manifest=Path(sys.argv[1])
batch=json.loads(manifest.read_text())
folder=manifest.parent
state=folder/'status.json'
def status(**kw):
    tmp=state.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(pid=os.getpid(),updated_ns=time.time_ns(),**kw),indent=2))
    tmp.replace(state)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def call(args,log,timeout):
    with log.open('a') as f:
        f.write('\n$ '+' '.join(map(str,args))+'\n');f.flush()
        sp.run([sys.executable,'-B',*map(str,args)],stdout=f,stderr=sp.STDOUT,check=True,timeout=timeout)
assert not state.exists(),'batch already started'
for p,h in batch['hashes'].items():assert sha(p)==h,(p,'changed since freeze')
done=[]
try:
    for task in batch['tasks']:
        spec=folder/(task['case']+'.json')
        spec.write_text(json.dumps(task,indent=2))
        out=Path('results')/task['run']
        assert not out.exists()
        if task['mode']=='replay':
            task['source_sha']=sha(Path(task['source'])/'send.jsonl')
            spec.write_text(json.dumps(task,indent=2))
        status(state='running',current=task['run'],completed=done)
        print('START',task['run'],flush=True)
        call(['short/run.py',spec],folder/'batch.log',task['n']*.25+180)
        for script in ['audit','visibility']+(['episodes','quality_v2'] if task['mode']=='live' else ['resources']):
            call(['short/'+script+'.py',out],folder/'batch.log',120)
        done.append(task['run'])
        status(state='running',current=None,completed=done)
        print('DONE',task['run'],flush=True)
    status(state='complete',current=None,completed=done)
except BaseException as exc:
    status(state='failed',current=task['run'],completed=done,error=str(exc))
    traceback.print_exc()
    raise
