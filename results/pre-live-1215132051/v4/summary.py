from pathlib import Path
import csv,json
rows=[]
for d in sorted(Path('results').glob('pre-live-*')):
    data=json.loads((d/'audit.json').read_text())
    cfg=json.loads((d/'config.json').read_text())
    for name,m in data['methods'].items():
        rows.append(dict(run=d.name,method=name,heartbeat_min=cfg['policy']['heartbeat_min'],
            delta_calm=cfg['policy']['delta_calm'],guard_period=cfg['period'],warmup_s=data['warmup_s'],
            n=data['inputs'],n_eval=data['inputs']-100,stored=m['stored'],eval_stored=m['post_warmup'],
            cr_incl_warmup=round(100*(1-m['stored']/data['inputs']),4),cr_eval=round(m['cr'],4),
            near_n=data['near'],near_smape=m['near_smape'],near_no_late=m['near_no_late'],
            edges=data['crossings'],onset_max_ms=m['onset_ms'].get('max'),recovery_max_ms=m['recovery_ms'].get('max'),
            immediate_visible_p95_ms=m['immediate_ms'].get('p95'),commit_to_ack_p95_ms=m['decision_to_ack_ms'].get('p95'),
            late_n=len(m['delayed']),body_eval=m['body_bytes']))
with open('results/pilot-summary.csv','w') as f:
    writer=csv.DictWriter(f,fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
