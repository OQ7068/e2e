"""Read-only checks and offline equivalence tests before the new measurements."""
import sys,os,subprocess as sp
from pathlib import Path
from common import R,points,read,sha
sys.path[:0]=[str(R/'short'),str(R/'mini'),str(R)]
from path import discover,counters
from cluster import k
from retention import Point
from adapters import extra
from csmon import prepare
assert __debug__ and not os.environ.get('PILOT_SHORT')
sp.run(['sha256sum','--quiet','-c','mini/frozen.sha256'],check=True)
p=discover()
assert p==read('results/direction-20261215-131221/identity.json')
assert '2895-in' in counters(p['open5gs-upf1']['ip'])
assert k('get','pod','pilot-pg','-o','jsonpath={.status.phase}')=='Running'
assert k('get','pvc','pilot-db-v1','-o','jsonpath={.status.phase}')=='Bound'
import json
pods=json.loads(k('get','pods','-o','json'))['items']
jobs=json.loads(k('get','jobs','-o','json'))['items']
assert not any(x['metadata']['name']!='pilot-pg' and x['status'].get('phase') in ('Running','Pending') for x in pods)
assert not any(x.get('status',{}).get('active',0) for x in jobs)
assert any(c['type']=='Ready' and c['status']=='True' for x in pods if x['metadata']['name']=='pilot-pg' for c in x['status']['conditions'])
pts=points();assert len(pts)==800
s=read('mini/settings.json')['b1'];expected=read('mini/schedule.json')['b1']
for m in ('fixed','sdt'):
    obj=extra[m](*s[m]);events={str(i):[q.index for q in e] for i,t,v in pts[100:] if (e:=obj.observe(Point(i,t,v)))}
    events.update({str(i):[i] for i in range(100)})
    assert events==expected[m]
    print(m,'offline requests',sum(int(i)>=100 for i in events),flush=True)
msgs,scale,n=prepare()
assert n==3464
print('PASS: identities, idle cluster, frozen schedules, CSMON byte-level decode',len(msgs),flush=True)
