"""Fail-fast sequential orchestration. No automatic repeats."""
import sys,os,subprocess as sp,time
from pathlib import Path
from common import save,sha
out=Path(sys.argv[1])
assert out.is_dir() and not (out/'status.json').exists()
env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
state=dict(state='running',pid=os.getpid(),completed=[])
def update():save(out/'status.json',state)
def step(label,args,timeout):
    state['current']=label;update();print('START',label,flush=True)
    with (out/(label+'.log')).open('w') as log:
        sp.run([sys.executable,'-B',*args],env=env,stdout=log,stderr=sp.STDOUT,check=True,timeout=timeout)
    state['completed'].append(label);update();print('PASS',label,flush=True)
try:
    step('preflight',['section63/preflight.py'],120)
    step('network',['section63/network.py',str(out)],1000)
    step('storage',['section63/storage.py',str(out)],180)
    step('processing',['section63/performance_v2.py',str(out)],600)
    step('memory',['section63/memory_csmon.py',str(out)],600)
    step('report',['section63/report.py',str(out)],120)
    state.update(state='complete',current=None);update()
except BaseException as e:
    state.update(state='failed',error=repr(e));update();raise
