"""Verify final run provenance and export window/marker details without changing raw data."""
import json,sys,hashlib,csv
from pathlib import Path
f=Path(sys.argv[1])
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(name,rows):
    if not rows:return
    with (f/name).open('w',newline='') as h:
        w=csv.DictWriter(h,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader();w.writerows(rows)
manifest=read(f/'manifest.json')
state=read(f/'status.json')
assert state['state']=='complete' and state['completed']==[t['run'] for t in manifest['tasks']]
for p,h in manifest['hashes'].items():assert sha(p)==h,p
for p,h in read(f/'amendment-1.json')['hashes'].items():assert sha(p)==h,p
windows=[];markers=[];streams=[];configs=[]
for t in manifest['tasks']:
    d=Path('results')/t['run']
    c=read(d/'config.json');configs.append(c)
    assert all(v=='Succeeded' for v in read(d/'jobs.json').values())
    a=read(d/'audit.json')
    assert a['inputs']==t['n']
    if t['mode']=='replay':
        src=Path(t['source'])
        assert c['source_sha']==sha(src/'send.jsonl')
        pts=[x['point'] for x in map(json.loads,(src/'send.jsonl').read_text().splitlines()) if 'point' in x]
        assert read(d/'source-points.json')==pts
        sent=[x['point'] for x in map(json.loads,(d/'send.jsonl').read_text().splitlines()) if 'point' in x]
        assert [p[2] for p in sent]==[p[2] for p in pts]
        continue
    q=read(d/'quality.json');ep=read(d/'episodes.json')
    assert q['traffic']['sent']==q['traffic']['received']
    for w in q['windows']:
        row={k:v for k,v in w.items() if k!='absolute_relative_error'}
        row.update(run=t['run'],case=t['case'])
        row.update({'error_'+k:v for k,v in w.get('absolute_relative_error',{}).items()})
        windows.append(row)
    delayed=[e for e in ep['episodes'] if e['delay_steps']>0]
    for e in delayed:
        markers.append(dict(run=t['run'],**{k:v for k,v in e.items() if k!='same_poll_new_indices'},
            same_poll_new_indices=json.dumps(e['same_poll_new_indices']),
            smape_after_minus_without=e['after_hit']-e['after_without_marker'],
            smape_after_minus_before=e['after_hit']-e['before_hit']))
    streams.append(dict(case=t['case'],sent=q['traffic']['sent'],received=q['traffic']['received'],
        closed=len(ep['episodes']),delayed=len(delayed),open_at_cutoff=ep['open_at_cutoff'],
        delayed_improved=sum(e['after_hit']<e['after_without_marker'] for e in delayed),
        delayed_worsened=sum(e['after_hit']>e['after_without_marker'] for e in delayed),
        delayed_tied=sum(e['after_hit']==e['after_without_marker'] for e in delayed)))
write('window-minima.csv',windows)
write('delayed-impact.csv',markers)
active=sum((c['until']-c['start'])/1e9+18 for c in configs)
span=(configs[-1]['until']-configs[0]['start'])/1e9+18
result=dict(verified_runs=len(configs),source_replays=9,raw_audit_passes=len(configs),
            net_input_seconds=sum(t['n']*.25 for t in manifest['tasks']),
            scheduled_active_seconds=active,first_to_last_scheduled_seconds=span,
            between_run_and_resume_seconds=span-active,streams=streams,
            timing_note='Scheduled windows plus 18s setup each; excludes local validation time. First attempt stopped after A, then a long wait preceded resumption.',
            verification_sha=sha(__file__))
(f/'verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
