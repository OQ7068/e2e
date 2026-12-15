from pathlib import Path
import json,sys
p=Path(sys.argv[1])
def lines(f):return list(map(json.loads,(p/f).read_text().splitlines()))
db=json.loads((p/'db.json').read_text())
assert [x['idx'] for x in db]==[0,1,3,4]
assert [x['idx'] for x in sorted(db,key=lambda x:x['serial_id'])]==[0,3,1,4]
assert [v['new'] for v in lines('tel.jsonl') if 'new' in v]==[1,1,2,0]
assert [v['rejected'] for v in lines('send.jsonl') if 'rejected' in v]==[409]
assert [i for w in lines('watch.jsonl') for m,i in w['hits']]==[0,3,1,4]
print('PASS: out-of-order, two-record commit, idempotent retry, atomic conflict rollback')
