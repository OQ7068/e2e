import json,sys
from pathlib import Path
out=Path(sys.argv[1])
cfg=json.loads((out/'config.json').read_text())
assert cfg['mode']=='replay' and len(cfg['methods'])==1
m=cfg['methods'][0]
def read(name):
    return list(map(json.loads,(out/(name+'.jsonl')).read_text().splitlines()))
s=read('send')
r=read(m)
assert 'begin' in s[0] and 'done' in s[-1] and 'begin' in r[0]
assert sum('new' in a for a in s)==len(r)-1
data=dict(method=m,inputs=cfg['n'],body_bytes=sum(a.get('size',0) for a in s),
          sender_eth0_tx=s[-1]['tx']-s[0]['tx'],
          sender_cpu_ms=(s[-1]['cpu']-s[0]['cpu'])/1e6,receiver_cpu_ms=(r[-1]['cpu']-r[0]['cpu'])/1e6,
          sender_maxrss_kib=s[-1]['rss'],receiver_maxrss_kib=r[-1]['rss'])
assert data['sender_eth0_tx']>data['body_bytes']
boundary=[a for a in s if 'steady' in a]
if boundary:
    cut=cfg['policy']['warmup_points']
    b,=boundary
    last=max([a for a in r if 'ids' in a and max(a['ids'])<cut],key=lambda a:a['ack'])
    scored=[a for a in s if a.get('idx',-1)>=cut]
    assert last['ack']<b['steady']<min(a['point'][1] for a in s if 'point' in a and a['point'][0]>=cut)
    data['steady']=dict(inputs=cfg['n']-cut,body_bytes=sum(a['size'] for a in scored),
                        sender_eth0_tx=s[-1]['tx']-b['tx'],sender_cpu_ms=(s[-1]['cpu']-b['cpu'])/1e6,
                        receiver_cpu_ms=(r[-1]['cpu']-last['cpu'])/1e6)
    assert data['body_bytes']>data['steady']['body_bytes'] and data['sender_eth0_tx']>data['steady']['sender_eth0_tx']>=data['steady']['body_bytes']
print(data)
(out/'resources.json').write_text(json.dumps(data,indent=2))
