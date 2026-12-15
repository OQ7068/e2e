"""Build a curated local handoff. No cluster manifests, kubeconfig or credentials."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import hashlib
root=Path.cwd()
files=[Path(f) for f in ['PILOT_REPORT.md','README.md','check_online.py','check_reference.py','retention.py','frozen.sha256']]
files+=list(Path('frozen').rglob('*'))+list(Path('pilot').glob('*'))
for pattern in ['pre-*','direction-*','pilot-*']:
    for p in Path('results').glob(pattern):
        files+=list(p.rglob('*')) if p.is_dir() else [p]
files=sorted(set(p for p in files if p.is_file() and p.suffix!='.pyc' and not p.is_symlink()))
assert not any('secret' in p.name.lower() or 'credentials' in p.name.lower() or p.name=='job.json' for p in files)
for p in files:
    if p.suffix in ['.json','.jsonl']:
        assert all(f not in p.read_bytes() for f in [b'"token"',b'"password"',b'PGPASSWORD'])
manifest=Path('results/pilot.sha256')
manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in files))
name='TelSift-pilot-20261215.zip'
with ZipFile(name,'w',ZIP_DEFLATED) as z:
    for p in files+[manifest]: z.write(p)
    z.write('../comnet/LINUX_STATUS.md','LINUX_STATUS.md')
with ZipFile(name) as z: assert z.testzip() is None
print(len(files),Path(name).stat().st_size,hashlib.sha256(Path(name).read_bytes()).hexdigest())
