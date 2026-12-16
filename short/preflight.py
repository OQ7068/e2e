"""Read-only environment verification; output excludes credentials and Pod specs."""
import json,sys,subprocess as sp,hashlib,platform,os
from pathlib import Path
from path import discover,counters
from cluster import k,sql

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert __debug__ and not os.environ.get('PILOT_SHORT')
assert sha('pilot/candidate.json')==sha('short/candidate.json')=='ebe81a9adfbb188643f3ff4af5646f6e5a54da5d49e3e096e51c29be37cfb705'
sp.run(['sha256sum','-c','frozen.sha256'],check=True)
p=discover()
prior=json.loads(Path('results/direction-20261215-131221/identity.json').read_text())
assert p==prior,'identity changed; repeat independent direction verification'
counter=counters(p['open5gs-upf1']['ip'])
old=json.loads(Path('results/direction-20261215-131221/recovery-delta.json').read_text())
assert counter['2895-in']>=old['after']['open5gs-upf1']['2895-in'],'counter reset'
assert k('get','pod','pilot-pg','-o','jsonpath={.status.phase}')=='Running'
assert k('get','pvc','pilot-db-v1','-o','jsonpath={.status.phase}')=='Bound'
settings=[sql('show '+k) for k in ['server_version','fsync','synchronous_commit']]
assert settings[1:]==['on','on'],settings
images=sp.check_output(['docker','image','inspect','python:3.10-slim','telsift-dbclient:pilot',
                       'postgres:16-alpine','--format','{{.RepoTags}} {{.Id}}'],text=True)
print(json.dumps(dict(identity=p,counter=counter,postgres=settings,images=images.splitlines(),
                      python=platform.python_version(),platform=platform.platform(),
                      candidate_sha=sha('short/candidate.json')),indent=2))
