"""Run with python3 -B verify.py path/to/life-1216160820-a6ba.zip. Offline only."""
from pathlib import Path
import tempfile,sys,subprocess,hashlib,json,csv,zipfile,shutil
src=Path(sys.argv[1]).resolve()
assert hashlib.sha256(src.read_bytes()).hexdigest()=='85aee227b0097ac283d56150ac82e2c8605fde638b1e499eaf1a687ea8791622'
dst=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t:
    with zipfile.ZipFile(src) as z:
        assert z.testzip() is None
        z.extractall(t)
    d=Path(t)/src.stem
    for line in (d/'SHA256SUMS').read_text().splitlines():
        sha,name=line.split('  ',1)
        assert hashlib.sha256((d/name).read_bytes()).hexdigest()==sha
    files=['instances.csv','phases.csv','verification.json','timeline.csv']
    orig=[(d/f).read_bytes() for f in files]
    subprocess.run([sys.executable,'-B',str(d/'audit.py'),str(d)],check=True)
    assert orig==[(d/f).read_bytes() for f in files]
    def logs(f):return [json.loads(l) for l in (d/f).read_text().splitlines() if l.startswith('{')]
    tx=logs('tx.log')
    seen={(k,i):r['seen'] for r in logs('rx.log') if r['kind']=='hits' for _,k,i,ts,x in r['rows']}
    rows=list(csv.DictReader((d/'instances.csv').open()))
    names={}
    for a in rows:
        k=a.pop('stream');n=a['name'].split('-')[-1]
        a['name']=n if n!='p1' else ('p1-new' if n+'-old' in names.values() else 'p1-old')
        names[k]=a['name']
        ps=[p for p in tx if p.get('stream')==k and p['kind']=='point']
        sends=[p for p in tx if p.get('stream')==k and p['kind']=='sent']
        assert len(ps)==int(a['points']) and sum(p['i']<100 for p in sends)==100
        assert sum(len(p['ids']) for p in sends)==int(a['writes'])
        edges=[p for i,p in enumerate(ps) if i and (p['x']<=800000)!=(ps[i-1]['x']<=800000)]
        assert len(edges)==int(a['edges'])
        pairs=[(p,ps[p['i']+1]) for p in edges if p['i']+1<len(ps)]
        a['edges_with_next']=len(pairs)
        a['visible_before_next']=sum(seen[k,p['i']]<q['ts'] for p,q in pairs)
        a['startup_rows']=100
        a['later_rows']=int(a['writes'])-100
        a['startup_body_share_pct']=round(100*int(a['startup_body_B'])/(int(a['startup_body_B'])+int(a['later_body_B'])),3)
    with (dst/'instances-public.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    for col in ('requests','edges_with_next','visible_before_next','startup_body_B','later_body_B','later_rows'):
        print(col,sum(int(a[col]) for a in rows))
    events={(names[a['stream']],a['kind']):a['t'] for a in tx if a['kind'] in ('join','retire')}
    print('old to new seconds',(events['p1-new','join']-events['p1-old','retire'])/1e9)
    timeline=list(csv.DictReader((d/'timeline.csv').open()))
    print('snapshots',len(timeline),'rss',set(a['rss'] for a in timeline))
    with (dst/'timeline-relative.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['seconds','seq','phase','ready','states','rss_KiB'])
        for a in timeline:w.writerow([(int(a['t'])-int(timeline[0]['t']))/1e9,a['seq'],a['phase'],a['active'],a['states'],a['rss']])
    for f in ['phases.csv','verification.json']:shutil.copy(d/f,dst/f)
