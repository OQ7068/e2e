"""Create a curated, checksum-verified handoff after report.py."""
import sys,json,csv,hashlib,zipfile,datetime,re
from pathlib import Path
folder=Path(sys.argv[1])
def read(p):return json.loads(Path(p).read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
def csvrows(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
manifest=read(folder/'manifest.json')
state=read(folder/'status.json')
assert state['state']=='complete'
for p,h in manifest['hashes'].items():assert digest(Path(p).read_bytes())==h,p
for p,h in read(folder/'amendment-1.json')['hashes'].items():assert digest(Path(p).read_bytes())==h,p
q=csvrows(folder/'quality-visibility.csv')
r=csvrows(folder/'resources.csv')
pairs=csvrows(folder/'paired-differences.csv')
def span(v):
    return f'{min(v):.3f}–{max(v):.3f}' if v else '无'
lines=['# TelSift 短版正式实验交接','',
       '推荐版已完成，包含 4 次在线采集和 9 次单方法重放。所有正式数据与先导数据分开保存。',
       'A 为固定阶梯，B 为三个预先冻结的随机种子。三轮资源重放使用 A 的同一输入，按 FGT、GTF、TFG 排序。',
       '', '## 在线质量与可见性','',
       '|流|TelSift 稳态削减率 %|Guarded 稳态削减率 %|TelSift 近阈值 SMAPE %|Guarded 近阈值 SMAPE %|TelSift 新增迟发|',
       '|---|---:|---:|---:|---:|---:|']
for task in manifest['tasks']:
    if task['mode']!='live':continue
    v={a['method']:a for a in q if a['run']==task['run']}
    def num(m,k):
        value=v[m][k]
        return f'{float(value):.3f}' if value else '—'
    lines.append(f"|{task['case']}|{num('tel','cr_steady_pct')}|{num('guard','cr_steady_pct')}|{num('tel','near_smape')}|{num('guard','near_smape')}|{v['tel']['late_n']}|")
passes=sum(a['budget_within_1pp']=='True' for a in q if a['method']=='tel')
lines+=['',f'稳态预算差不超过 1 个百分点的流为 {passes}/4。全程与稳态削减率、在线和离线误差、越界及恢复、迟发与未闭合信息见 quality-visibility.csv 和各流原始文件。',
        '', '## 系统开销','',
        '|窗口|对照|指标|TelSift 相对对照的削减率范围 %|','|---|---|---|---:|']
for window in ['full','steady']:
    for baseline in ['full','guard']:
        for metric in ['body_bytes','sender_eth0_tx','sender_cpu_ms','receiver_cpu_ms']:
            values=[float(a['reduction_pct']) for a in pairs if a['window']==window and a['baseline']==baseline and a['metric']==metric and a['reduction_pct']]
            lines.append(f'|{window}|{baseline}|{metric}|{span(values)}|')
lines+=['','逐轮值及配对差见 resources.csv、paired-differences.csv。负削减率表示开销增加。逻辑行字节不含索引和物理磁盘开销。CPU 包含进程内计量成本，接口 TX 包含协议开销及少量背景流量。',
        '', '## 复核与限制','',
        '冻结清单、原始日志、数据库行快照、任务状态和逐条核验文件随包提供。第一次批处理在接收地址核验处停止，保留了 status-initial.json、batch.log 和修正说明 amendment-1.json。修正后复用 A，未重跑，也未调整算法、负载或计分区间。',
        '发送端绑定 UE 隧道，接收端看到 UPF 转发地址。查询轮询给出首次可查时间上界。三个 B 种子和三轮固定输入重放仅支持有限场景与系统波动描述。短流无法证明长时间稳定性。未执行 8000 点长流、第二预算档或双 UE 实验。',
        '', '## 复现','',
        '从 telsift-e2e 根目录设置 KUBECTL 为本机 minikube 的 kubectl 路径，检查身份与哈希。复现命令和限制见 short/README.md。原始批次目录不可覆盖，新的正式运行须使用新批次名。']
v=read(folder/'verification.json')
improved=sum(x['delayed_improved'] for x in v['streams'])
worsened=sum(x['delayed_worsened'] for x in v['streams'])
opened=sum(x['open_at_cutoff'] for x in v['streams'])
lines+=['','## 运行核验与时间','',
        f"13 次任务的状态和数据一致性检查通过，9 次重放均核对源哈希与原始值。净输入 {v['net_input_seconds']:.0f} 秒，含每次计划启动及收尾窗口的合计为 {v['scheduled_active_seconds']/60:.2f} 分钟。",
        f"从首次计划启动至末次窗口结束约 {v['first_to_last_scheduled_seconds']/60:.2f} 分钟。地址核验停止后有约 35 分钟的等待，延长了总历时。该等待未计入上述运行窗口。",
        f"新增迟发代表点共 {improved+worsened} 个，其中固定同批其他点后，局部 SMAPE 改善 {improved} 次、变差 {worsened} 次。另有 {opened} 条流在截止时仍有未闭合区间。逐条结果见 delayed-impact.csv。",
        '预标窗口的最小值误差见 window-minima.csv。全体观察值和未闭合状态均保留。verification.json 记录复核及时间口径。']
(folder/'HANDOFF.md').write_text('\n'.join(lines)+'\n')
files={}
def add(p,name=None):
    p=Path(p)
    assert p.is_file() and not p.is_symlink(),p
    files[str(name or p)]=p
for p in Path('short').glob('*.py'):add(p)
for p in ['short/README.md','short/candidate.json','retention.py','frozen.sha256','pilot/candidate.json',
          'results/pre-live-1215132051/phases.json','results/direction-20261215-131221/identity.json',
          'results/direction-20261215-131221/recovery-delta.json']:add(p)
for p in Path('frozen').rglob('*'):
    if p.is_file() and p.suffix in ('.py','.csv','.md'):add(p)
allowed={'.json','.jsonl','.csv','.log','.stderr','.png','.md'}
for p in folder.iterdir():
    if p.is_file() and p.suffix in allowed:add(p)
for task in manifest['tasks']:
    d=Path('results')/task['run']
    for p in d.iterdir():
        if p.is_file() and p.suffix in allowed:add(p)
for name,p in files.items():
    if p.suffix in ('.json','.jsonl'):
        b=p.read_bytes()
        assert not any(s in b for s in [b'"password":',b'"token":',b'"PGPASSWORD":',b'BEGIN PRIVATE KEY']),name
checks=''.join(digest(p.read_bytes())+'  '+name+'\n' for name,p in sorted(files.items()))
archive=folder/'TelSift-短版交接.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name,p in sorted(files.items()):z.write(p,name)
    z.writestr('SHA256SUMS',checks)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for line in z.read('SHA256SUMS').decode().splitlines():
        h,n=line.split('  ',1)
        assert digest(z.read(n))==h,n
print(archive,archive.stat().st_size,digest(archive.read_bytes()))
