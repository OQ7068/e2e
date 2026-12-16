"""Summarize the completed B1 replay and prior B1 cost measurements."""
import json,csv,hashlib
from pathlib import Path
d=Path(__file__).resolve().parent
root=Path.cwd()
def read(p):return json.loads(p.read_text())
def lines(p):return [json.loads(s) for s in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=read(d/'summary.json')
assert len(s)==4
runs=[(a['run'],a['resources']['method'],a['max_jitter_ms']) for a in s]
runs += [('short-1215165405-m1'+suffix,m,None) for suffix,m in [('f','full'),('g','guard'),('t','tel')]]
rows=[]
for run,m,jitter in runs:
    p=Path('results')/run
    assert all(x=='Succeeded' for x in read(p/'jobs.json').values())
    send=lines(p/'send.jsonl')
    packets=[x for x in send if x.get('method')==m]
    db=[x for x in read(p/'db.json') if x['method']==m]
    r=read(p/'resources.json')
    for window,cut,metrics in [('full',0,r),('steady',100,r['steady'])]:
        rows.append(dict(method=m,run=run,window=window,inputs=metrics['inputs'],
            requests=sum(a['idx']>=cut for a in packets),rows=sum(a['idx']>=cut for a in db),
            body_bytes=metrics['body_bytes'],sender_eth0_tx=metrics['sender_eth0_tx'],
            sender_cpu_ms=metrics['sender_cpu_ms'],receiver_cpu_ms=metrics['receiver_cpu_ms'],
            sender_maxrss_kib=r['sender_maxrss_kib'] if cut==0 else None,
            receiver_maxrss_kib=r['receiver_maxrss_kib'] if cut==0 else None,
            max_jitter_ms=jitter))
with (d/'cost-b1.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
text=['# B1 四种基线重放结果','',
      '四次定时重放均通过脚本校验。输入为已有 B1，前 100 点全发，新增控制器随后重置。原始在线质量以既有分析为准。Full、Guarded、TelSift 的成本取此前 B1 重放。','',
      '|方法|窗口|请求|行数|正文 B|发送 TX B|发送 CPU ms|接收 CPU ms|',
      '|---|---|---:|---:|---:|---:|---:|---:|']
for a in sorted(rows,key=lambda x:(x['window']!='steady',x['method'])):
    text.append(f"|{a['method']}|{a['window']}|{a['requests']}|{a['rows']}|{a['body_bytes']}|{a['sender_eth0_tx']}|{a['sender_cpu_ms']:.2f}|{a['receiver_cpu_ms']:.2f}|")
text+=['',f"四次重放的最大调度偏差为 {max(a['max_jitter_ms'] for a in s):.3f} ms，低于 250 ms 上限。",
       '每法仅一次资源测量。工作点的记录数不同，不能推断同预算或统计显著优势。TX 包含协议和背景流量，CPU 包含计量开销。全程 RSS 及逐项数据见 cost-b1.csv。']
(d/'HANDOFF.md').write_text('\n'.join(text)+'\n')
print('\n'.join(text))
