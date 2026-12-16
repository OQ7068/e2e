"""Replay every accepted observation through a fresh frozen controller per UID."""
import sys,json,csv,hashlib,zipfile,statistics
from pathlib import Path
from collections import defaultdict
d=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(d))
from retention import TelSift,Point
from core import key,metric
assert __debug__
plan=json.loads((d/'plan.json').read_text())
def read(name):
    return [json.loads(l) for l in (d/name).read_text().splitlines() if l.strip() not in ('READY','')]
def write(name,rows):
    with (d/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
host=read('host.jsonl')
tx=read('tx.log')
rx=read('rx.log')
assert tx[-1]['kind']=='end' and tx[-1]['states']==0 and rx[-1]['kind']=='end'
assert not any(a['kind']=='failed' for a in tx)
lists=[a for a in host if a['kind']=='list']
snap=[a for a in tx if a['kind']=='snapshot']
assert len(lists)==len(snap)
stable={a['phase']:a['seq'] for a in host if a['kind']=='stable'}
assert set(stable)==set(range(7))
joins={};gone={};expected={};uids=defaultdict(set);first={};last={};status={}
for j,(a,b) in enumerate(zip(lists,snap)):
    assert a['seq']==b['seq']==j and a['phase']==b['phase']
    active={key(o['uid']):o for o in a['targets']}
    for k,o in active.items():
        first.setdefault(k,j)
        uids[o['name']].add(o['uid'])
        last[k]=j
        expected[k]=0
    for k in list(expected):
        if k not in active:
            expected[k]+=1
            if expected[k]==3:
                status[k]=j
                del expected[k]
    assert b['active']==len(active) and b['states']==len(expected)
    if j>=stable[a['phase']]:
        assert len(active)==(plan['stages']+[0])[a['phase']]
assert len(first)==9 and len(uids)==8 and len(uids[plan['run']+'-p1'])==2
points=defaultdict(list)
miss=defaultdict(list)
sent=defaultdict(list)
for a in tx:
    k=a.get('stream')
    if a['kind']=='join':
        assert k not in joins and a['seq']==first[k]
        joins[k]=a
    elif a['kind']=='retire':
        assert k not in gone and a['seq']==status[k]
        gone[k]=a
    elif a['kind']=='point':points[k].append(a)
    elif a['kind']=='miss':miss[k].append(a)
    elif a['kind']=='sent':sent[k].append(a)
assert set(joins)==set(gone)==set(first)==set(points)==set(sent)
seen={}
for a in rx:
    if a['kind']=='hits':
        for _,k,i,ts,x in a['rows']:
            assert (k,i) not in seen and a['seen']>=ts
            seen[k,i]=(ts,x,a['seen'])
summary=[]
expected_keys=set()
for k,j in joins.items():
    obj=TelSift(plan['policy'])
    uid=k.split('/')[1]
    ps=points[k]
    assert len(ps)>=104 and len(ps)==gone[k]['n']
    assert not any(a['tick']<=ps[-1]['tick'] for a in miss[k]),('interior miss',k)
    assert ps[-1]['tick']-ps[0]['tick']+1==len(ps)
    if j['name'].endswith('-p0'):
        assert first[k]<=stable[0] and last[k]>=stable[5]
        assert all(k in {key(o['uid']) for o in a['targets']} for a in lists[stable[0]:stable[5]+1])
    outputs=[];edges=late=0;lags=[];first_hit=None
    for i,a in enumerate(ps):
        assert a['i']==i and a['x']==metric(i,uid)
        batch=obj.observe(Point(i,a['ts'],a['x']))
        ids=[p.index for p in batch]
        assert a['ids']==ids
        if i<100:assert ids==[i]
        if i and (a['x']<=800000)!=(ps[i-1]['x']<=800000):
            assert i in ids
            edges+=1
        if ids:outputs.append((i,ids))
        for p in batch:
            ts,x,hit=seen[k,p.index]
            assert (ts,x)==(p.timestamp_ns,p.value) and hit>=a['ts']
            expected_keys.add((k,p.index))
            late+=int(p.index<i)
            if p.index==0:first_hit=hit
        if i:lags.append((a['ts']-ps[i-1]['ts'])/1e6)
    assert outputs==[(a['i'],a['ids']) for a in sent[k]]
    assert gone[k]['open']==bool(obj.b_i) and gone[k]['pending']==bool(obj.phi and not obj.sent)
    delete=next(a for a in host if a['kind']=='delete_request' and a['name']==j['name'] and a['t']>lists[first[k]]['t'])
    assert all(a['t']>=delete['t'] for a in miss[k]),('pre-delete miss',k)
    assert first_hit>=lists[first[k]]['t']
    summary.append(dict(name=j['name'],stream=k,points=len(ps),edges=edges,late=late,
        requests=len(outputs),writes=sum(len(ids) for _,ids in outputs),
        startup_body_B=sum(a['size'] for a in sent[k] if a['i']<100),
        later_body_B=sum(a['size'] for a in sent[k] if a['i']>=100),
        first_ready_list_to_hit_ms=(first_hit-lists[first[k]]['t'])/1e6,
        delete_request_to_retire_ms=(gone[k]['t']-delete['t'])/1e6,
        first_absent_to_retire_ms=(gone[k]['t']-lists[last[k]+1]['t'])/1e6,
        median_gap_ms=statistics.median(lags),max_gap_ms=max(lags),tail_poll_errors=len(miss[k]),
        open_at_retirement=gone[k]['open'],pending_at_retirement=gone[k]['pending']))
assert expected_keys==set(seen) and len(seen)==rx[-1]['rows']
write('instances.csv',summary)
write('timeline.csv',snap)
phases=[]
for phase in range(6):
    begin=snap[stable[phase]]
    end=[a for a in snap if a['phase']==phase][-1]
    assert end['active']==end['states']==plan['stages'][phase]
    phases.append(dict(phase=phase,count=end['active'],seconds=(end['t']-begin['t'])/1e9,
        collector_cpu_ms=(end['cpu']-begin['cpu'])/1e6,collector_tx_B=end['tx']-begin['tx'],
        rss_start_KiB=begin['rss'],rss_end_KiB=end['rss']))
write('phases.csv',phases)
result=dict(mode=plan['mode'],uids=len(summary),samples=sum(s['points'] for s in summary),rows=len(seen),
            edges=sum(s['edges'] for s in summary),late=sum(s['late'] for s in summary),
            retirements=len(gone),tail_poll_errors=sum(map(len,miss.values())),final_states=0,
            discovery_errors=sum(a['kind']=='discovery_error' for a in host))
print('PASS',result)
(d/'verification.json').write_text(json.dumps(result,indent=2))
files=sorted(p for p in d.iterdir() if p.is_file() and p.name!='SHA256SUMS')
(d/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in files))
if plan['mode']=='kubernetes':
    with zipfile.ZipFile(d.with_suffix('.zip'),'w',zipfile.ZIP_DEFLATED) as z:
        for p in files+[d/'SHA256SUMS']:z.write(p,d.name+'/'+p.name)
    with zipfile.ZipFile(d.with_suffix('.zip')) as z:assert z.testzip() is None
