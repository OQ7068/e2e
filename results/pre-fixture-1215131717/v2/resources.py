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
print(data)
(out/'resources.json').write_text(json.dumps(data,indent=2))
