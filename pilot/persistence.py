"""Verify exact pilot table contents before/after a graceful test-db restart."""
from cluster import sql,k
import json,hashlib,time
from pathlib import Path
def digest():
    rows=sql('select row_to_json(p) from points p order by serial_id')
    return dict(count=len(rows.splitlines()),sha256=hashlib.sha256(rows.encode()).hexdigest())
def restarts():
    return int(k('get','pod','pilot-pg','-o','jsonpath={.status.containerStatuses[0].restartCount}'))
assert not any(j['status'].get('active') for j in json.loads(k('get','jobs','-o','json'))['items'])
before=digest()
old=restarts()
assert before['count'] and sql("select count(*) from pg_stat_activity where datname='pilot' and pid<>pg_backend_pid()")=='0'
k('exec','pilot-pg','--','gosu','postgres','pg_ctl','stop','-m','fast','-W')
for _ in range(60):
    time.sleep(1)
    if restarts()>old:break
k('wait','--for=condition=Ready','pod/pilot-pg','--timeout=60s')
after=digest()
proof=dict(before=before,after=after,old=old,new=restarts())
print(proof)
assert before==after and proof['new']>old
Path('results/pilot-restart.json').write_text(json.dumps(proof,indent=2))
