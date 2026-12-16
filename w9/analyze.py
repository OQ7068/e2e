"""Python 3.10+, standard library. Use original Linux project paths."""
import csv,json,sys,hashlib,statistics,zipfile,math
from pathlib import Path
from decimal import Decimal
D=Path(__file__).resolve().parent
R=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else D.parent
assert __debug__
T=800000
methods=['full','guard','tel','tel_no_late']
cuts=['end','plus5','final']
checks=[]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(file,rows):
    with (D/file).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def ratio(n,d):return round(100*n/d,6) if d else 'NA'
def depth(x):return max(0,1-x/T)
def grade(x):return sum(x<=v for v in (720000,560000,400000))
def load(p):return json.loads(p.read_text())
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
protocol=D/'protocol.md'
assert sha(protocol)=='693332f182257db05106eef7b72f092b72eac4b9742ceb688da07e968ea331a9'
inputs=dict()
for l in protocol.read_text().split('```text\n')[1].split('```')[0].strip().splitlines():
    h,p=l.split('  ',1)
    assert sha(R/p)==h,p
    inputs[p]=h
with zipfile.ZipFile(R/next(p for p in inputs if p.endswith('.zip'))) as z:
    for p,h in inputs.items():
        if p.startswith(('results/','short/')) and not p.endswith('.zip'):
            assert hashlib.sha256(z.read(p)).hexdigest()==h,p
idx,=[a for a in read(R/'windows-handoff/INDEX.csv') if a['package_path']=='01-live/window-minima.csv']
assert inputs[idx['linux_source']]==inputs['windows-handoff/'+idx['package_path']]==idx['sha256']
refs=read(R/idx['linux_source'])
checks.append(f'PASS protocol digest and {len(inputs)} input hashes, short ZIP member equality, index and minima source')
records=[]
for case,n,late_count in [('a',400,1),('b1',800,19),('b2',800,21),('b3',800,19)]:
    run='short-1215145844-'+case
    d=R/'results'/run
    cfg=load(d/'config.json');start=cfg['start']
    assert cfg['mode']=='live' and cfg['run']==run and cfg['n']==n and cfg['policy']['sla_limit']==T
    logs=lines(d/'send.jsonl')
    pts=[p['point'] for p in logs if 'point' in p]
    assert [p[0] for p in pts]==list(range(n))
    ts=[p[1] for p in pts];x=[p[2] for p in pts]
    assert all(a<b for a,b in zip(ts,ts[1:])) and all(math.isfinite(v) and v>=0 for v in x)
    export={};db={};hits={};nh=ns=0
    for p in logs:
        if 'ids' not in p:continue
        for i in p['ids']:
            k=p['method'],i
            assert 0<=i<=p['idx']<n and ts[p['idx']]<=p['dec']<=p['sent']
            export[k]=min(export.get(k,n),p['idx']);ns+=1
    raw=load(d/'db.json')
    for p in raw:
        i=p['idx'];k=p['method'],i
        assert p['run']==run and p['stream']==cfg['stream'] and (p['obs'],p['val'])==(ts[i],x[i])
        db[k]=min(db.get(k,p['received']),p['received'])
    watch=lines(d/'watch.jsonl')
    assert all(a['visible']<=b['start'] for a,b in zip(watch,watch[1:]))
    for p in watch:
        assert p['start']<=p['visible']
        for m,i in p['hits']:
            k=m,i;nh+=1
            assert ts[export[k]]<=db[k]<=p['visible']
            hits[k]=min(hits.get(k,p['visible']),p['visible'])
    horizon=watch[-1]['visible']
    assert export.keys()==db.keys()==hits.keys() and all(('full',i) in hits for i in range(n))
    late={i for (m,i),j in export.items() if m=='tel' and j>i}
    ep=load(d/'episodes.json')
    assert len(late)==late_count and ep['open_at_cutoff']==(case=='b2')
    assert {(i,export['tel',i]) for i in late}=={(e['idx'],e['end']) for e in ep['episodes'] if e['delay_steps']>0}
    assert all(export['tel',export['tel',i]]==export['tel',i] for i in late)
    warm=cfg['policy']['warmup_points']*.25
    if case=='a':
        plan=[];t=-1.
        for duration,pps in load(d/'phases.json'):
            u=t+duration
            if pps<T/(1028*8):
                a,b=max(t,warm),min(u,n*.25)
                if a<b:
                    if plan and plan[-1][1]==a:plan[-1][1]=b
                    else:plan.append([a,b,'planned_low'])
            t=u
    else:plan=load(d/'plan.json')['windows']
    ref=[p for p in refs if p['run']==run]
    assert len(plan)==len(ref)==(4 if case=='a' else 8)
    checks.append(f'PASS {case}: points={n}, unique send=db=watch={len(hits)}, duplicates send/db/watch={ns-len(hits)}/{len(raw)-len(hits)}/{nh-len(hits)}, late={len(late)}, open={ep["open_at_cutoff"]}, windows={len(plan)}, followup_s={(horizon-start)/1e9:.6f}')
    def query(m,ids,limit):
        base='tel' if m=='tel_no_late' else m
        return [(x[i],hits[base,i],i) for i in ids if (base,i) in hits and hits[base,i]<=limit and not (m=='tel_no_late' and i in late)]
    for num,((a,b,kind),f) in enumerate(zip(plan,ref),1):
        assert (a,b,kind)==(float(f['start_s']),float(f['end_s']),f['kind'])
        ids=[i for i in range(n) if max(a,warm)<=(ts[i]-start)/1e9<b]
        j=min(ids,key=x.__getitem__)
        assert (len(ids),j,x[j])==(int(f['points']),int(f['full_min_index']),float(f['full_min']))
        truth=x[j];onset=next((ts[i] for i in ids if x[i]<=560000),None)
        end=start+int(Decimal(str(b))*10**9)
        for cut,limit in zip(cuts,[end,end+5000000000,horizon]):
            for m in methods:
                cens=limit>horizon
                q=[] if cens else query(m,ids,limit)
                v,_,k=min(q) if q else (None,None,None)
                confirm=min((h for val,h,i in q if val<=560000),default=None)
                assert v is None or v>=truth
                if m=='full' and cut=='final':assert len(q)==len(ids) and v==truth
                if confirm is not None:assert onset is not None and confirm>=onset
                status='censored' if cens else 'unknown' if not q else 'correct' if grade(v)==grade(truth) else 'under'
                records.append(dict(run=run,case=case,window=num,start_s=a,end_s=b,kind=kind,points=len(ids),method=m,cut=cut,
                    cutoff_rel_ns=limit-start,followup_rel_ns=horizon-start,truth_index=j,truth_bps=truth,truth_grade=grade(truth),
                    truth_depth_pct=depth(truth)*100,truth_violation=int(truth<=T),available=len(q) if not cens else 'NA',
                    estimate_index=k if q else 'NA',estimate_bps=v if q else 'NA',estimate_grade=grade(v) if q else 'NA',
                    estimate_depth_pct=depth(v)*100 if q else 'NA',estimate_violation=int(v<=T) if q else 'NA',
                    status=status,unknown=int(status=='unknown'),censored=int(cens),depth_error_pp=100*(depth(truth)-depth(v)) if q else 'NA',
                    severe_truth=int(onset is not None),severe_estimate=int(v<=560000) if q else 'NA',
                    onset_rel_ns=onset-start if onset else 'NA',confirm_rel_ns=confirm-start if confirm else 'NA',
                    delay_ms=(confirm-onset)/1e6 if confirm else 'NA'))
assert len(records)==336
lookup={(r['case'],r['window'],r['cut'],r['method']):r for r in records}
def peer(r,m):return lookup[r['case'],r['window'],r['cut'],m]
def ok(r):return r['status']=='correct'
def change(r,m):
    u=peer(r,m)
    if r['censored']:return 'censored'
    if ok(r) and not ok(u):return u['status']+'_to_correct'
    if ok(u) and not ok(r):return 'correct_to_'+r['status']
    return 'both_correct' if ok(r) else 'neither_correct'
effects=[]
for r in records:
    if r['method']!='tel':continue
    u=peer(r,'tel_no_late')
    assert r['censored'] or r['available']>=u['available']
    effects.append(dict(run=r['run'],case=r['case'],window=r['window'],kind=r['kind'],cut=r['cut'],truth_grade=r['truth_grade'],
        extra_rows=r['available']-u['available'] if not r['censored'] else 'NA',without_grade=u['estimate_grade'],with_grade=r['estimate_grade'],
        without_status=u['status'],with_status=r['status'],change=change(r,'tel_no_late'),without_delay_ms=u['delay_ms'],with_delay_ms=r['delay_ms']))
grades=[];matrix=[];thresholds=[];pairs=[]
def binary(s,line):
    pos=[r for r in s if r['truth_bps']<=line]
    hit=sum(not r['unknown'] and r['estimate_bps']<=line for r in pos)
    uk=sum(r['unknown'] for r in pos)
    return dict(P=len(pos),TP=hit,FN_known=len(pos)-hit-uk,unknown_positive=uk,unconfirmed=len(pos)-hit,recall_pct=ratio(hit,len(pos)))
for group in ['a','b1','b2','b3','B_all']:
    for kind in (['all'] if group=='a' else ['all','short','sustained']):
        for cut in cuts:
            for m in methods:
                info=dict(group=group,kind=kind,cut=cut,method=m)
                pool=[r for r in records if (r['case'].startswith('b') if group=='B_all' else r['case']==group) and (kind=='all' or r['kind']==kind) and r['cut']==cut and r['method']==m]
                s=[r for r in pool if not r['censored']]
                known=[r for r in s if not r['unknown']]
                errors=[r['depth_error_pp'] for r in known]
                lag=[r['delay_ms'] for r in known if r['delay_ms']!='NA']
                counts=dict(windows=len(pool),censored=len(pool)-len(s),followed=len(s),known=len(known),unknown=len(s)-len(known))
                c=sum(map(ok,s));severe=binary(s,560000)
                assert len(lag)==severe['TP']
                grades.append(dict(**info,**counts,coverage_pct=ratio(len(known),len(s)),correct=c,under=len(known)-c,over=0,correct_pct=ratio(c,len(s)),
                    mae_pp=statistics.mean(errors) if errors else 'NA',**severe,delay_n=len(lag),median_ms=statistics.median(lag) if lag else 'NA',max_ms=max(lag) if lag else 'NA'))
                for g in range(4):
                    sub=[r for r in s if r['truth_grade']==g]
                    matrix.append(dict(**info,truth=g,n=len(sub),**{'G'+str(i):sum(r['estimate_grade']==i for r in sub) for i in range(4)},unknown=sum(r['unknown'] for r in sub)))
                if cut=='final':
                    for factor in [5,7,9,10,11]:
                        thresholds.append(dict(**info,**counts,factor=factor/10,line_bps=factor*80000,**binary(s,factor*80000)))
                if m=='tel':
                    for base in ['guard','tel_no_late']:
                        changes=[change(r,base) for r in s]
                        pairs.append(dict(**info,reference=base,followed=len(s),censored=len(pool)-len(s),**{v:changes.count(v) for v in ['both_correct','under_to_correct','unknown_to_correct','correct_to_under','correct_to_unknown','neither_correct']}))
for name,data in [('windows',records),('grades',grades),('confusion',matrix),('thresholds',thresholds),('marker_effect',effects),('paired',pairs)]:write(name+'.csv',data)
checks.append('PASS all window boundaries, first argmins, times, values, co-batched immediate points, Full final completeness, subset monotonicity and delay nonnegativity.')
checks.append('Censored and unknown method-window-cut rows incl. A and diagnostic: '+str((sum(r['censored'] for r in records),sum(r['unknown'] for r in records))))
(D/'checks.txt').write_text('\n'.join(checks)+'\n')
# Supplementary paired timing, selected after examining the prespecified results.
timing=[]
for g in ['a','b1','b2','b3','B_all']:
    f=[r for r in records if r['method']=='tel' and r['cut']=='final' and (r['case'].startswith('b') if g=='B_all' else r['case']==g)]
    common=[r for r in f if r['delay_ms']!='NA' and peer(r,'guard')['delay_ms']!='NA']
    diff=[r['delay_ms']-peer(r,'guard')['delay_ms'] for r in common]
    after=[(r['confirm_rel_ns']-int(Decimal(str(r['end_s']))*10**9))/1e6 for r in f if r['delay_ms']!='NA']
    after=[x for x in after if x>0]
    timing.append(dict(group=g,windows=len(f),common_hits=len(common),tel_first=sum(x<0 for x in diff),
        guard_first=sum(x>0 for x in diff),ties=diff.count(0),
        tel_median_ms=statistics.median(r['delay_ms'] for r in common) if common else 'NA',
        guard_median_ms=statistics.median(peer(r,'guard')['delay_ms'] for r in common) if common else 'NA',
        tel_after_end_n=len(after),after_end_min_ms=min(after,default='NA'),after_end_max_ms=max(after,default='NA')))
write('timing_posthoc.csv',timing)
