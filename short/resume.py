"""Continue the frozen batch after a documented postprocessing-only correction."""
import json,sys,time,subprocess as sp,os,hashlib,traceback
from pathlib import Path
folder=Path(sys.argv[1])
manifest=json.loads((folder/'manifest.json').read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for p,h in manifest['hashes'].items():assert sha(p)==h,(p,'frozen file changed')
amend=json.loads((folder/'amendment-1.json').read_text())
for p,h in amend['hashes'].items():assert sha(p)==h,(p,'amendment changed')
initial=json.loads((folder/'status-initial.json').read_text())
assert initial['state']=='failed' and initial['current']==manifest['tasks'][0]['run'] and not initial['completed']
state=folder/'status.json'
def status(**kw):
    tmp=state.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(pid=os.getpid(),updated_ns=time.time_ns(),**kw),indent=2))
    tmp.replace(state)
def call(args,timeout):
    with (folder/'resume.log').open('a') as f:
        f.write('\n$ '+' '.join(map(str,args))+'\n');f.flush()
        sp.run([sys.executable,'-B',*map(str,args)],stdout=f,stderr=sp.STDOUT,check=True,timeout=timeout)
done=[]
try:
    a=Path('results')/manifest['tasks'][0]['run']
    assert all(v=='Succeeded' for v in json.loads((a/'jobs.json').read_text()).values())
    assert (a/'audit.json').exists() and (a/'edges.json').exists() and (a/'episodes.json').exists()
    status(state='running',current=a.name,completed=done)
    call(['short/quality_v2.py',a],120)
    done.append(a.name)
    for task in manifest['tasks'][1:]:
        spec=folder/(task['case']+'.json')
        out=Path('results')/task['run']
        assert not out.exists()
        if task['mode']=='replay':
            task['source_sha']=sha(Path(task['source'])/'send.jsonl')
        spec.write_text(json.dumps(task,indent=2))
        status(state='running',current=task['run'],completed=done)
        print('START',task['run'],flush=True)
        call(['short/run.py',spec],task['n']*.25+180)
        for script in ['audit','visibility']+(['episodes','quality_v2'] if task['mode']=='live' else ['resources']):
            call(['short/'+script+'.py',out],120)
        done.append(task['run'])
        status(state='running',current=None,completed=done)
        print('DONE',task['run'],flush=True)
    status(state='complete',current=None,completed=done)
except BaseException as exc:
    status(state='failed',current=task['run'] if 'task' in globals() else a.name,completed=done,error=str(exc))
    traceback.print_exc()
    raise
