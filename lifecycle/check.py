"""Offline negative and boundary checks. Does not open sockets."""
from pathlib import Path
import json,ast
root=Path(__file__).resolve().parents[1]
assert __debug__
for n in ['core','worker','run','audit']:
    ast.parse((root/'lifecycle'/(n+'.py')).read_text(),feature_version=(3,10))
ns={}
exec((root/'retention.py').read_text()+'\n'+(root/'lifecycle/core.py').read_text(),ns)
cfg=json.loads((root/'short/candidate.json').read_text())['policy']
ev=[]
r=ns['Registry'](cfg,lambda kind,**x:ev.append((kind,x)))
key=ns['key']
a,b,c=[dict(uid=u,name=n) for u,n in [('aaa1','same'),('bbb2','other'),('ccc3','same')]]
ka,kb,kc=map(key,['aaa1','bbb2','ccc3'])
r.sync(0,[a,b])
old=r.states[ka]['obj']
survivor=r.states[kb]['obj']
for i in range(102):
    r.observe(ka,'aaa1',i,ns['metric'](i,'aaa1'),i)
    r.observe(kb,'bbb2',i,ns['metric'](i,'bbb2'),i)
assert old.b_i and old.phi and not old.sent
r.sync(1,[b,c])
assert ka in r.states and r.states[kc]['obj'] is not old
for k,u in [(kc,'aaa1'),(ka,'aaa1')]:
    try:r.observe(k,u,0,30,1)
    except ValueError:pass
    else:raise AssertionError('stale UID accepted')
assert r.states[kc]['n']==0
for i in range(100):
    p,=r.observe(kc,'ccc3',i,1000000,i)
    assert p.index==i and p.value==1000000
r.sync(2,[b,c])
assert ka in r.states
r.sync(3,[b,c])
assert ka not in r.states and ev[-1][1]['pending']
assert r.states[kb]['obj'] is survivor and r.states[kb]['n']==102
r.sync(4,[c])
r.sync(5,[b,c])
assert r.states[kb]['miss']==0 and r.states[kb]['obj'] is survivor
for i in range(6,9):r.sync(i,[])
assert not r.states
print('PASS: pending cutoff, stale UID rejection, replacement warmup, survivor, transient absence, 3-list retirement')
