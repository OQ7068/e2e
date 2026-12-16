# TelSift 短版正式实验交接

推荐版已完成，包含 4 次在线采集和 9 次单方法重放。所有正式数据与先导数据分开保存。
A 为固定阶梯，B 为三个预先冻结的随机种子。三轮资源重放使用 A 的同一输入，按 FGT、GTF、TFG 排序。

## 在线质量与可见性

|流|TelSift 稳态削减率 %|Guarded 稳态削减率 %|TelSift 近阈值 SMAPE %|Guarded 近阈值 SMAPE %|TelSift 新增迟发|
|---|---:|---:|---:|---:|---:|
|a|80.333|78.667|3.862|2.327|1|
|b1|75.571|77.857|1.772|2.144|19|
|b2|75.143|77.857|1.698|2.019|21|
|b3|75.000|77.857|1.593|1.919|19|

稳态预算差不超过 1 个百分点的流为 0/4。全程与稳态削减率、在线和离线误差、越界及恢复、迟发与未闭合信息见 quality-visibility.csv 和各流原始文件。

## 系统开销

|窗口|对照|指标|TelSift 相对对照的削减率范围 %|
|---|---|---|---:|
|full|full|body_bytes|60.506–60.506|
|full|full|sender_eth0_tx|57.832–62.370|
|full|full|sender_cpu_ms|49.010–50.920|
|full|full|receiver_cpu_ms|66.529–68.733|
|full|guard|body_bytes|-88.136–-88.136|
|full|guard|sender_eth0_tx|-86.852–-77.458|
|full|guard|sender_cpu_ms|-47.251–-32.849|
|full|guard|receiver_cpu_ms|-62.488–-42.136|
|steady|full|body_bytes|80.572–80.572|
|steady|full|sender_eth0_tx|78.804–82.960|
|steady|full|sender_cpu_ms|61.006–61.968|
|steady|full|receiver_cpu_ms|80.242–81.156|
|steady|guard|body_bytes|8.892–8.892|
|steady|guard|sender_eth0_tx|9.166–20.603|
|steady|guard|sender_cpu_ms|-20.967–-4.968|
|steady|guard|receiver_cpu_ms|-3.687–12.885|

逐轮值及配对差见 resources.csv、paired-differences.csv。负削减率表示开销增加。逻辑行字节不含索引和物理磁盘开销。CPU 包含进程内计量成本，接口 TX 包含协议开销及少量背景流量。

## 复核与限制

冻结清单、原始日志、数据库行快照、任务状态和逐条核验文件随包提供。第一次批处理在接收地址核验处停止，保留了 status-initial.json、batch.log 和修正说明 amendment-1.json。修正后复用 A，未重跑，也未调整算法、负载或计分区间。
发送端绑定 UE 隧道，接收端看到 UPF 转发地址。查询轮询给出首次可查时间上界。三个 B 种子和三轮固定输入重放仅支持有限场景与系统波动描述。短流无法证明长时间稳定性。未执行 8000 点长流、第二预算档或双 UE 实验。

## 复现

从 telsift-e2e 根目录设置 KUBECTL 为本机 minikube 的 kubectl 路径，检查身份与哈希。复现命令和限制见 short/README.md。原始批次目录不可覆盖，新的正式运行须使用新批次名。

## 运行核验与时间

13 次任务的状态和数据一致性检查通过，9 次重放均核对源哈希与原始值。净输入 1600 秒，含每次计划启动及收尾窗口的合计为 31.43 分钟。
从首次计划启动至末次窗口结束约 67.42 分钟。地址核验停止后有约 35 分钟的等待，延长了总历时。该等待未计入上述运行窗口。
新增迟发代表点共 60 个，其中固定同批其他点后，局部 SMAPE 改善 51 次、变差 9 次。另有 1 条流在截止时仍有未闭合区间。逐条结果见 delayed-impact.csv。
预标窗口的最小值误差见 window-minima.csv。全体观察值和未闭合状态均保留。verification.json 记录复核及时间口径。
