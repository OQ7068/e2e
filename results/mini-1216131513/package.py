"""Curate the B1 handoff without cluster configuration or credentials."""
from pathlib import Path
import hashlib,json,zipfile
d=Path('results/mini-1216131513')
def sha(b):return hashlib.sha256(b).hexdigest()
files=set()
def include(p):
    assert p.is_file() and not p.is_symlink(),p
    files.add(p)
for p in d.iterdir():
    if p.is_file() and p.suffix in {'.json','.csv','.md','.log','.py'}:include(p)
for s in json.loads((d/'summary.json').read_text()):
    for p in (Path('results')/s['run']).iterdir():
        if p.is_file() and p.suffix in {'.json','.jsonl','.csv','.log'}:include(p)
for p in Path('mini').iterdir():
    if p.is_file() and p.suffix in {'.json','.csv','.md','.py','.sha256','.txt'}:include(p)
for p in Path('short').iterdir():
    if p.is_file() and p.suffix in {'.py','.json','.md'}:include(p)
for p in Path('frozen').rglob('*'):
    if p.is_file() and p.suffix in {'.py','.csv','.md'}:include(p)
for p in ['retention.py','frozen.sha256','results/direction-20261215-131221/identity.json',
          'results/mixed-cost-1215165405/resources.csv']:
    include(Path(p))
for name in ['short-1215145844-b1','short-1215165405-m1f','short-1215165405-m1g','short-1215165405-m1t']:
    for p in (Path('results')/name).iterdir():
        if p.is_file() and p.suffix in {'.json','.jsonl','.csv'}:include(p)
for p in files:
    if p.suffix in {'.json','.jsonl','.log'}:
        assert not any(v in p.read_bytes() for v in [b'"password":',b'"token":',b'"PGPASSWORD":',b'BEGIN PRIVATE KEY']),p
manifest=''.join(sha(p.read_bytes())+'  '+str(p)+'\n' for p in sorted(files))
(d/'SHA256SUMS').write_text(manifest)
out=d/'TelSift-B1基线交接.zip'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(files):z.write(p)
    z.write(d/'SHA256SUMS')
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    for line in manifest.splitlines():
        h,p=line.split('  ',1)
        assert sha(z.read(p))==h,p
print(out,out.stat().st_size,sha(out.read_bytes()))
