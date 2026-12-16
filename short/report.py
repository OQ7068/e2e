"""Postprocess a completed frozen batch. Never changes raw experiment files."""
import sys,json,csv,hashlib,zipfile,os
from pathlib import Path
import numpy as np
folder=Path(sys.argv[1])
manifest=json.loads((folder/'manifest.json').read_text())
state=json.loads((folder/'status.json').read_text())
assert state['state']=='complete' and len(state['completed'])==len(manifest['tasks'])
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines()]
def writecsv(name,rows):
    assert rows
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with (folder/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
resource=[]
quality=[]
late=[]
paired=[]
for task in manifest['tasks']:
    d=Path('results')/task['run']
    cfg=read(d/'config.json')
    audit=read(d/'audit.json')
    sizes={r['method']:r for r in read(d/'db-sizes.json')}
    if task['mode']=='replay':
        rr=read(d/'resources.json')
        steady=rr.pop('steady')
        for window,values in [('full',rr),('steady',steady)]:
            resource.append(dict(run=task['run'],round=task['round'],method=cfg['methods'][0],window=window,
                **{k:v for k,v in values.items() if k!='method'},
                logical_rows=sizes[cfg['methods'][0]]['rows'] if window=='full' else None,
                logical_row_bytes=sizes[cfg['methods'][0]]['logical_row_bytes'] if window=='full' else None))
        continue
    q=read(d/'quality.json')
    ep=read(d/'episodes.json')
    edges=read(d/'edges.json')
    for m,v in audit['methods'].items():
        ee=[e for e in edges if e['method']==m]
        closure=ep['episodes'] if m=='tel' else []
        quality.append(dict(run=task['run'],case=task['case'],seed=task.get('seed'),method=m,
            inputs=audit['inputs'],near_points=audit['near'],stored=v['stored'],steady_stored=v['post_warmup'],
            logical_row_bytes=sizes[m]['logical_row_bytes'],near_smape=v['near_smape'],near_no_late_smape=v['near_no_late'],**q['methods'][m],
            tel_minus_guard_steady_cr_pp=q['budget_tel_minus_guard_pp']['cr_steady_pct'],
            budget_within_1pp=q['budget_tel_minus_guard_pp']['within_1pp_steady'],
            onset_n=sum(e['edge']=='onset' for e in ee),recovery_n=sum(e['edge']=='recovery' for e in ee),
            edges_before_next=sum(e['before_next'] for e in ee),
            onset_max_ms=v['onset_ms'].get('max'),recovery_max_ms=v['recovery_ms'].get('max'),
            immediate_visible_p95_ms=v['immediate_ms'].get('p95'),
            late_n=len(v['delayed']),late_visible_p95_ms=v['late_ms'].get('p95'),
            marker_closures=len(closure) if m=='tel' else None,
            already_exported_markers=sum(e['already_exported'] for e in closure) if m=='tel' else None,
            open_at_cutoff=ep['open_at_cutoff'] if m=='tel' else None))
    for e in ep['episodes']:
        late.append(dict(run=task['run'],**{k:v for k,v in e.items() if k!='same_poll_new_indices'},
                         same_poll_new_indices=json.dumps(e.get('same_poll_new_indices',[]))))
writecsv('resources.csv',resource)
writecsv('quality-visibility.csv',quality)
if late:writecsv('marker-episodes.csv',late)
for rnd in (1,2,3):
    for window in ('full','steady'):
        subset={r['method']:r for r in resource if r['round']==rnd and r['window']==window}
        for baseline in ('full','guard'):
            for metric in ('body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms'):
                a,b=subset['tel'][metric],subset[baseline][metric]
                paired.append(dict(round=rnd,window=window,baseline=baseline,metric=metric,
                                   tel=a,baseline_value=b,difference=a-b,
                                   reduction_pct=(100*(b-a)/b if b else None)))
writecsv('paired-differences.csv',paired)

# Earliest complete interval with a newly exported marker, in the predeclared stream order.
figure=None
for task in manifest['tasks']:
    if task['mode']!='live':continue
    d=Path('results')/task['run']
    ep=read(d/'episodes.json')['episodes']
    choices=sorted((e for e in ep if e['delay_steps']>0),key=lambda e:e['begin'])
    if not choices:continue
    e=choices[0]
    cfg=read(d/'config.json')
    pts=[r['point'] for r in lines(d/'send.jsonl') if 'point' in r]
    db=read(d/'db.json')
    vis={(m,i):w['visible'] for w in lines(d/'watch.jsonl') for m,i in w['hits']}
    hit=e['first_hit_ns'];marker=e['idx']
    begin,end=e['begin'],e['end']
    first=pts[0][1]
    t=np.array([(p[1]-first)/1e9 for p in pts])
    x=np.array([p[2] for p in pts])
    rows=[]
    for i in range(begin,end+1):
        row=dict(idx=i,seconds=t[i],reference=x[i])
        for m in cfg['methods']:
            rr=sorted((r for r in db if r['method']==m),key=lambda r:r['idx'])
            for label,ids in [('before',[r for r in rr if vis[m,r['idx']]<hit]),
                              ('after',[r for r in rr if vis[m,r['idx']]<=hit]),
                              ('without_marker',[r for r in rr if vis[m,r['idx']]<=hit and not(m=='tel' and r['idx']==marker)])]:
                row[m+'_'+label]=float(np.interp(t[i],[(r['obs']-first)/1e9 for r in ids],
                                      [r['val'] for r in ids])) if ids else None
        rows.append(row)
    writecsv('first-delayed-episode.csv',rows)
    os.environ.setdefault('MPLCONFIGDIR','/tmp/telsift-mpl')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,4.5))
    tt=[r['seconds'] for r in rows]
    ax.plot(tt,[r['reference']/1e6 for r in rows],color='black',marker='.',label='Full observations')
    for label,style,title in [('before','--','TelSift before first visibility'),
                              ('after','-','TelSift after first visibility'),
                              ('without_marker',':','TelSift without marker')]:
        ax.plot(tt,[r['tel_'+label]/1e6 if r['tel_'+label] is not None else np.nan for r in rows],style,label=title)
    ax.axvline(t[marker],color='grey',alpha=.6,label='Marker observation')
    ax.axhline(cfg['policy']['sla_limit']/1e6,color='grey',lw=.8)
    ax.set(xlabel='Time since first observation (s)',ylabel='Uplink rate (Mbit/s)',
           title=task['run']+' · first delayed-marker episode')
    ax.legend(fontsize=8);fig.tight_layout();fig.savefig(folder/'first-delayed-episode.png',dpi=160);plt.close(fig)
    figure=task['run']+' indices '+str(begin)+'–'+str(end)
    break
summary=dict(tasks=len(state['completed']),live_streams=4,resource_runs=9,
             steady_budget_passes=sum(r['budget_within_1pp'] for r in quality if r['method']=='tel'),
             delayed_markers=sum(r['late_n'] for r in quality if r['method']=='tel'),
             first_delayed_episode=figure,report_sha=sha(__file__))
(folder/'report-summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
