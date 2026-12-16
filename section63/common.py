import json,hashlib,csv
from pathlib import Path
R=Path(__file__).resolve().parents[1]
SRC=R/'results/short-1215145844-b1'
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines()]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False))
def points():return [r['point'] for r in lines(SRC/'send.jsonl') if 'point' in r]
def table(p,rows):
    if not rows:return
    with Path(p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
