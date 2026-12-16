"""Continue after the local CSMON benchmark adapter error; do not repeat network or scalar runs."""
import sys,subprocess as sp,os
from pathlib import Path
from common import read,save
out=Path(sys.argv[1])
old=read(out/'status-initial.json')
assert old['state']=='failed' and old['current']=='processing'
assert old['completed']==['preflight','network','storage']
assert (out/'processing-runs.csv').is_file() and (out/'processing-summary.csv').is_file()
env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
state=dict(state='running',completed=old['completed']+['scalar_processing'],current=None)
def update():save(out/'status.json',state)
try:
    for label,script in [('block_processing','processing_blocks'),('memory','memory_csmon'),('report','report')]:
        state['current']=label;update();print('START',label,flush=True)
        with (out/(label+'.log')).open('w') as log:
            sp.run([sys.executable,'-B','section63/'+script+'.py',str(out)],env=env,
                   stdout=log,stderr=sp.STDOUT,check=True,timeout=600)
        state['completed'].append(label);update();print('PASS',label,flush=True)
    state.update(state='complete',current=None);update()
except BaseException as e:
    state.update(state='failed',error=repr(e));update();raise
