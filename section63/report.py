"""Build provenance-aware section 6.3 tables from measured and reused data."""
import sys,statistics,platform,os
from pathlib import Path
from common import R,read,lines,table,save,sha
import csv
out=Path(sys.argv[1])
def csvread(p):
    with Path(p).open(newline='') as f:return list(csv.DictReader(f))
prior=[('full','short-1215165405-m1f'),('guard','short-1215165405-m1g'),('tel','short-1215165405-m1t')]
prior += [(m,'short-1216131513-x'+s) for m,s in [('adap','a'),('dmp','d'),('perf','p'),('chg','c')]]
prior += [(m,read(out/(m+'.json'))['run']) for m in ('fixed','sdt')]
rows=[]
for m,run in prior:
    new=m in ('fixed','sdt')
    p=out/m if new else R/'results'/run
    cfg=read(p/'config.json');send=lines(p/'send.jsonl')
    packets=[r for r in send if r.get('method')==m and 'ids' in r]
    db=[r for r in read(p/'db.json') if r['method']==m]
    metrics=read(p/'resources.json')
    sizes=next(x for x in read(p/'db-sizes.json') if x['method']==m)
    for window,cut,n in [('full',0,800),('steady',100,700)]:
        r=metrics if cut==0 else metrics['steady']
        count=sum(x['idx']>=cut for x in db)
        rows.append(dict(method=m,run=run,provenance='new_measured' if new else 'historical',
            window=window,inputs=n,requests=sum(x['idx']>=cut for x in packets),rows=count,
            record_cr_pct=100*(1-count/n),body_bytes=r['body_bytes'],sender_tx_bytes=r['sender_eth0_tx'],
            sender_cpu_ms=r['sender_cpu_ms'],receiver_cpu_ms=r['receiver_cpu_ms'],
            logical_bytes_full=sizes['logical_row_bytes'] if cut==0 else None,
            sender_peak_rss_kib=metrics['sender_maxrss_kib'] if cut==0 else None,
            receiver_peak_rss_kib=metrics['receiver_maxrss_kib'] if cut==0 else None,
            run_id_chars=len(run)))
table(out/'point-cost.csv',rows)
block=read(out/'csmon/resources.json')
blockrows=[]
for window in ('full','steady'):
    r=block[window]
    blockrows.append(dict(method='csmon',provenance='new_preencoded_transfer',window=window,
        input_observations=800 if window=='full' else 700,requests=r['requests'],stored_blobs=r['rows'],
        encoded_block_payload_bytes=3464,body_bytes=r['body_bytes'],sender_tx_bytes=r['sender_eth0_tx'],
        sender_cpu_ms=r['sender_cpu_ms'],receiver_cpu_ms=r['receiver_cpu_ms'],
        logical_bytes=block['logical_bytes' if window=='full' else 'steady_logical_bytes'],
        sender_peak_rss_kib=block['sender_maxrss_kib'] if window=='full' else None,
        receiver_peak_rss_kib=block['receiver_maxrss_kib'] if window=='full' else None))
table(out/'block-cost.csv',blockrows)
mem=csvread(R/'mini/memory.csv')
newmem=csvread(out/'csmon-memory-runs.csv')
mem=[dict(r,provenance='historical') for r in mem]+[dict(rep=r['rep'],method='csmon',n=r['n'],
    delta_kib=r['delta_kib'],provenance='new_measured') for r in newmem]
table(out/'memory-all-runs.csv',mem)
summ=[]
for m in sorted(set(r['method'] for r in mem)):
    for n in (100,500,1000,2000,5000):
        vals=[int(r['delta_kib']) for r in mem if r['method']==m and int(r['n'])==n]
        assert len(vals)==3
        summ.append(dict(method=m,n=n,median_kib=statistics.median(vals),min_kib=min(vals),max_kib=max(vals),
                         provenance='new_measured' if m=='csmon' else 'historical'))
table(out/'memory-summary.csv',summ)
storage=csvread(out/'storage.csv')
loaded=[r for r in storage if r['stage']=='loaded']
table(out/'storage-summary.csv',[dict(r,provenance='snapshot_reload') for r in loaded])
coverage=[
 dict(section='6.3.1',method=m,status='new_measured' if m in ('fixed','sdt') else 'historical',source=run)
 for m,run in prior]
coverage += [dict(section='6.3.1',method='csmon',status='new_preencoded_transfer',source='csmon/'),
             dict(section='6.3.1',method='physical_storage',status='snapshot_reload',source='storage.csv'),
             dict(section='6.3.2',method='point_methods',status='new_measured',source='processing-runs.csv'),
             dict(section='6.3.2',method='csmon',status='new_measured',source='csmon-processing-runs.csv'),
             dict(section='6.3.3',method='point_methods',status='historical',source='mini/memory.csv'),
             dict(section='6.3.3',method='csmon',status='new_measured',source='csmon-memory-runs.csv')]
table(out/'coverage.csv',coverage)
linesmd=['# §6.3 真机与本地性能补齐','',
 '本轮只使用 B1 冻结配置，无预算对齐或参数搜索。部分基线参数曾按前缀选取。原稿 Windows CSV/gzip 与质量实验继续单独引用。',
 '', '## 输出与存储','',
 'point-cost.csv 包含全程和后段请求、记录、正文、发送 Pod TX、两端 CPU、全程 RSS 与逻辑行字节。Fixed、SDT 本轮新增，其余七法复用历史实测。各法运行名宽度见 run_id_chars；正文按实际序列化计量，运行名等元数据影响字节数。',
 'CSMON 独立块路径使用 seed 42、factor 10、前缀绝对值 P99 尺度。前 100 点发送原始点，后段 11 块，末块 60 点加边缘填充。块编码体 3464 B，完整正文包含每块尺度、种子和原始时间戳；TX 包含协议开销。块先在主机编码，网络发送 CPU 不包含编码。接收端临时 bytea 表读回后解码核验，投影由种子重建，编码内含反馈解码。块数和点数不可直接比较。',
 'storage-summary.csv 为同一 PostgreSQL 会话内临时表快照复装。点式表复制原表结构及索引，按 serial_id 装载，块表单列。storage.csv 同时列空表和装载值。页粒度与索引影响小样本结果，不能推算 WAL、生产磁盘或长期写放大。',
 '', '## 在线处理','',
 'processing-runs.csv 与 processing-summary.csv 为八流、每流 5000 点、五轮的本地标量计算微基准。循环使用 B1，时间戳单调递增。预建输入与控制器，计入逐点决策和计数，排除 I/O、选参和构造。CPU 利用率按进程 CPU / 墙钟计算。CSMON 单列完整块编码与解码，编码含反馈，数值库线程数为 1。实际发送与接收 CPU 复用 point-cost.csv。',
 '', '## 内存','',
 'memory-summary.csv 为五档三次进程增量 RSS 的中位与范围。点式方法复用 mini/memory.csv，各流在 B1 的不同停止位置，区别于原稿每流 256 点。CSMON 用各流实际块状态、独立随机状态、缓冲和跟踪器，共享只读基矩阵与投影。预先生成真实块状态检查点，排除输出历史和临时解码区。峰值见 csmon-memory-runs.csv，含进程准备阶段。',
 '', '## 口径与限制','',
 'coverage.csv 标明新增、历史复用与快照复装。所有数据仅描述所用配置与输入。每种新增真实链路方法只有一次测量。TX 包含协议与背景流量，CPU 含计量开销。历史配置与原论文默认参数可能不同。不得据此主张同预算精度优势或统计显著性。',
 '未运行额外质量、异常检测、长流、预算搜索或 Windows 实验。']
(out/'HANDOFF.md').write_text('\n'.join(linesmd)+'\n')
save(out/'environment.json',dict(python=sys.version,platform=platform.platform(),threads=1,
    source_sha=sha(R/'results/short-1215145844-b1/send.jsonl'),
    previous_memory_sha=sha(R/'mini/memory.csv'),previous_cpu_sha=sha(R/'mini/cpu.csv'),
    frozen_settings_sha=sha(R/'mini/settings.json')))
print('report PASS',len(rows),'point rows',len(loaded),'storage rows',len(summ),'memory summaries')
