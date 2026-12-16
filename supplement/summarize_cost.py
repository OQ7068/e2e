"""Verify and summarize the completed mixed-cost batch. No cluster access."""
import csv,json,hashlib,sys,zipfile,math
from pathlib import Path
d=Path(sys.argv[1])
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def csvread(p):
    with Path(p).open(newline='') as f:return list(csv.DictReader(f))
def write(name,rows):
    with (d/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
state=read(d/'status.json');specs=read(d/'specs.json')
assert state['status']=='complete' and state['done']==[s['run'] for s in specs] and len(specs)==9
rows=csvread(d/'resources.csv')
assert len(rows)==18
index={(r['case'],r['method'],r['window']):r for r in rows}
assert len(index)==18
for s in specs:
    case=s['case'];method=s['methods'][0];run=Path('results')/s['run'];source=Path(s['source'])
    assert sha(source/'send.jsonl')==s['source_sha']
    assert all(x=='Succeeded' for x in read(run/'jobs.json').values())
    assert read(run/'source-points.json')==[r['point'] for r in map(json.loads,(source/'send.jsonl').read_text().splitlines()) if 'point' in r]
    assert read(run/'config.json')['policy']==read('short/candidate.json')['policy']
    assert read(run/'audit.json')['inputs']==800
    for window,n in [('full',800),('steady',700)]:
        r=index[case,method,window]
        assert r['run']==s['run'] and int(r['inputs'])==n
        assert int(r['stored'])==read(run/'audit.json')['methods'][method]['stored' if window=='full' else 'post_warmup']
comparisons=[]
for case in ['b1','b2','b3']:
    for window in ['full','steady']:
        for base in ['full','guard']:
            a=index[case,'tel',window];b=index[case,base,window]
            metrics=['body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms','stored']
            if window=='full':metrics+=['logical_bytes_full_only','sender_maxrss_kib','receiver_maxrss_kib']
            for metric in metrics:
                x,y=float(a[metric]),float(b[metric])
                comparisons.append(dict(case=case,window=window,baseline=base,metric=metric,
                    tel=x,baseline_value=y,difference=x-y,reduction_pct=100*(1-x/y) if y else None))
write('comparisons.csv',comparisons)
ranges=[]
for window in ['full','steady']:
    for base in ['full','guard']:
        metrics=['body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms','stored']
        if window=='full':metrics+=['logical_bytes_full_only','sender_maxrss_kib','receiver_maxrss_kib']
        for metric in metrics:
            vals=[r['reduction_pct'] for r in comparisons if r['window']==window and r['baseline']==base and r['metric']==metric]
            ranges.append(dict(window=window,baseline=base,metric=metric,min_reduction_pct=min(vals),max_reduction_pct=max(vals)))
write('ranges.csv',ranges)
def rg(window,base,metric):
    r=next(r for r in ranges if (r['window'],r['baseline'],r['metric'])==(window,base,metric))
    return f"{r['min_reduction_pct']:.2f}–{r['max_reduction_pct']:.2f}%"
text=['# TelSift 混合业务成本补测交接','',
      '九次历史输入定时重放均通过核验。B1、B2、B3 各运行 Full、Guarded、TelSift 一次，顺序为 FGT、GTF、TFG。原始在线质量结果仍在原 B 流目录。重放释放时间用于系统计量。','',
      '## TelSift 相对对照的削减率范围','',
      '|窗口|对照|应用正文|发送 Pod TX|发送 CPU|接收 CPU|写入记录数|',
      '|---|---|---:|---:|---:|---:|---:|']
for window in ['full','steady']:
    for base in ['full','guard']:
        text.append('|'+ '|'.join([window,base]+[rg(window,base,m) for m in ['body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms','stored']])+'|')
text+=['','负值表示 TelSift 成本更高。全程 800 点，稳态 700 点。逐流绝对值见 resources.csv，逐流配对差与百分比见 comparisons.csv，范围见 ranges.csv。',
       '全程逻辑行字节和进程峰值 RSS 见 resources.csv。逻辑行字节不含索引和物理磁盘占用。TX 包含协议及少量背景流量，CPU 包含进程计量开销。',
       '每个输入和方法只测一次。三个输入的范围用于描述差异，不能据此推断重复测量显著性。原始参数、源输入和既有结果未更改。',
       '', '## 复核','',
       '核验覆盖任务成功状态、源哈希、原始点、冻结策略、800/700 点窗口和数据库记录数。每次运行的原始日志、数据库快照及审计结果随包提供。']
(d/'HANDOFF.md').write_text('\n'.join(text)+'\n')
(d/'verification.json').write_text(json.dumps(dict(status='pass',runs=9,resource_rows=len(rows),
    comparison_rows=len(comparisons),summary_script_sha=sha(__file__)),indent=2))
print('\n'.join(text))
