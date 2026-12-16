"""Build the section 6.3 handoff with a source index and verified checksums."""
import sys,json,hashlib,zipfile
from pathlib import Path
from common import R,read,sha,table
out=Path(sys.argv[1]).resolve()
assert read(out/'status.json')['state']=='complete'
relative=out.relative_to(R)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# Explicitly include only experiment files, never kubeconfig or deployment manifests.
files={}
def add(p,name=None):
    p=Path(p)
    assert p.is_file() and not p.is_symlink(),p
    files[str(name or p.relative_to(R))]=p
for dirname in ('section63','short','mini','frozen'):
    for p in (R/dirname).rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix in {'.py','.json','.csv','.md','.sha256','.txt'}:add(p)
for n in ['retention.py','frozen.sha256','pilot/candidate.json',
          'results/direction-20261215-131221/identity.json',
          'results/mixed-cost-1215165405/resources.csv']:
    add(R/n)
for n in ['reference/baselines.py','revision_episode/reviewer_csmon.py']:
    add(R.parent/'comnet'/n,'../comnet/'+n)
add(R.parent/'comnet/TelSift-6.3真机补齐-Luna执行单.md','../comnet/TelSift-6.3真机补齐-Luna执行单.md')
prior=['short-1215145844-b1']+['short-1215165405-m1'+m for m in 'fgt']+['short-1216131513-x'+m for m in 'adpc']
index=[]
for name in prior:
    for p in sorted((R/'results'/name).iterdir()):
        if p.is_file() and p.suffix in {'.json','.jsonl','.csv'}:
            add(p)
            index.append(dict(path=str(p.relative_to(R)),sha256=digest(p),provenance='historical'))
for p in out.rglob('*'):
    if p.is_file() and p.suffix in {'.json','.jsonl','.csv','.log','.md','.py','.sha256'} and p.name!='SHA256SUMS':
        if p.suffix in {'.json','.jsonl','.csv'}:
            index.append(dict(path=str(p.relative_to(R)),sha256=digest(p),provenance='new_or_summary'))
table(out/'raw-index.csv',index)
add(out/'raw-index.csv')
for name,p in files.items():
    if p.suffix in {'.json','.jsonl','.log'}:
        b=p.read_bytes()
        assert not any(x in b for x in [b'"password":',b'"token":',b'"PGPASSWORD":',b'BEGIN PRIVATE KEY']),name
manifest=''.join(digest(p)+'  '+name+'\n' for name,p in sorted(files.items()))
(out/'SHA256SUMS').write_text(manifest)
zpath=out/'TelSift-6.3交接.zip'
with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name,p in sorted(files.items()):z.write(p,'telsift-e2e/'+name if not name.startswith('../comnet/') else 'comnet/'+name[len('../comnet/'):])
    z.writestr('telsift-e2e/'+str(relative/'SHA256SUMS'),manifest)
with zipfile.ZipFile(zpath) as z:
    assert z.testzip() is None
    for line in manifest.splitlines():
        h,n=line.split('  ',1)
        arc='comnet/'+n[len('../comnet/'):] if n.startswith('../comnet/') else 'telsift-e2e/'+n
        assert hashlib.sha256(z.read(arc)).hexdigest()==h,n
print(zpath,zpath.stat().st_size,digest(zpath))
