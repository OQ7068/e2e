"""Create a curated handoff of the completed cost batch. No cluster access."""
import json,hashlib,zipfile,sys
from pathlib import Path
d=Path(sys.argv[1])
def sha(b):return hashlib.sha256(b).hexdigest()
state=json.loads((d/'status.json').read_text())
assert state['status']=='complete' and len(state['done'])==9
files={}
def add(p,name=None):
    p=Path(p)
    assert p.is_file() and not p.is_symlink(),p
    files[str(name or p)]=p
for p in d.iterdir():
    if p.is_file() and p.suffix in {'.json','.jsonl','.csv','.log','.stderr','.md'}:add(p)
for run in state['done']+['short-1215145844-b1','short-1215145844-b2','short-1215145844-b3']:
    for p in (Path('results')/run).iterdir():
        if p.is_file() and p.suffix in {'.json','.jsonl','.csv','.log','.stderr'}:add(p)
for p in Path('short').iterdir():
    if p.is_file() and p.suffix in {'.py','.json','.md'}:add(p)
for p in Path('supplement').iterdir():
    if p.is_file() and p.suffix in {'.py','.json','.csv','.md','.sha256','.png','.pdf'}:add(p)
for p in Path('frozen').rglob('*'):
    if p.is_file() and p.suffix in {'.py','.csv','.md'}:add(p)
for p in ['retention.py','frozen.sha256','pilot/candidate.json',
          'results/direction-20261215-131221/identity.json',
          '../comnet/TelSift-混合成本补测执行单.md']:
    if p.startswith('../'):add(p,'comnet/TelSift-混合成本补测执行单.md')
    else:add(p)
for name,p in files.items():
    if p.suffix in {'.json','.jsonl','.log','.stderr'}:
        data=p.read_bytes()
        assert not any(x in data for x in [b'"password":',b'"token":',b'"PGPASSWORD":',b'BEGIN PRIVATE KEY',b'client-key-data:']),name
checks=''.join(sha(p.read_bytes())+'  '+name+'\n' for name,p in sorted(files.items()))
out=d/'TelSift-混合成本交接.zip'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name,p in sorted(files.items()):z.write(p,name)
    z.writestr('SHA256SUMS',checks)
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    for line in z.read('SHA256SUMS').decode().splitlines():
        h,name=line.split('  ',1)
        assert sha(z.read(name))==h,name
print(out,out.stat().st_size,sha(out.read_bytes()))
