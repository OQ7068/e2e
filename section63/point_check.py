"""Check original observation times, decision steps and resource boundaries."""
import sys
from pathlib import Path
from common import read,lines,points,table,save
d=Path(sys.argv[1]);m=sys.argv[2]
cfg=read(d/'config.json');src=points()
schedule=read('mini/schedule.json')['b1'][m]
send=lines(d/'send.jsonl');db=read(d/'db.json');watch=lines(d/'watch.jsonl')
assert [r['point'] for r in send if 'point' in r]==src
assert read(d/'source-points.json')==src
assert all(x=='Succeeded' for x in read(d/'jobs.json').values())
assert not any(set(x)&{'error','drop','rejected'} for x in send)
packets=[r for r in send if 'ids' in r]
assert {str(r['idx']):r['ids'] for r in packets}==schedule
assert all(r['attempt']==0 and r['new']==len(r['ids']) for r in packets)
expected=sorted(i for ids in schedule.values() for i in ids)
assert len(set(expected))==len(expected)
assert sorted(r['idx'] for r in db)==expected
assert all([r['idx'],r['obs'],r['val']]==src[r['idx']] and r['method']==m for r in db)
assert sorted(i for r in watch for name,i in r['hits'] if name==m)==expected
jitter=max(abs(r['released']-cfg['start']-(src[r['point'][0]][1]-src[0][1])) for r in send if 'point' in r)
assert jitter<250000000
b,=[r for r in send if 'steady' in r]
recv=lines(d/(m+'.jsonl'));last=max(r['ack'] for r in recv if 'ids' in r and max(r['ids'])<100)
assert last<b['steady']<min(r['released'] for r in send if 'point' in r and r['point'][0]>=100)
r=read(d/'resources.json')
for window,cut in [('full',0),('steady',100)]:
    r[window]=dict(requests=sum(x['idx']>=cut for x in packets),rows=sum(x['idx']>=cut for x in db))
save(d/'check.json',dict(method=m,max_jitter_ms=jitter/1e6,resources=r,
    db_sizes=read(d/'db-sizes.json'),source_time_preserved=True))
print(m,'PASS',len(packets),len(db),jitter/1e6,flush=True)
