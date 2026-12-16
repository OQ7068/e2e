# W9｜已知窗口内严重退化的确认与复盘

**给 Windows 端的结论**　三条混合输入中，窗口结束时 TelSift 和周期守卫各正确 15/24。结束后 5 秒及最终查询，TelSift 正确 24/24，守卫 15/24。收益集中在短谷。24 窗真值全部为 G2，分级区分力不足，不能据此主张一般四档分类能力、自动发现故障或更早告警。

## R1-4 / R1-5 可以使用的数字

查询只给窗口，不给最低点时刻。仅在原观测时间属于窗口、截止前已被查询进程看到的记录中取最小值。低估指等级偏低。深度 MAE 是有记录窗口的深度绝对误差均值，单位百分点。无记录记未知并计入正确率和严重退化召回分母。所有截止均无右删失。

|B1–B3 截止|方法|正确/随访|低估/高估/未知|有记录|深度 MAE|严重确认延迟中位数，ms（命中数）|
|---|---|---:|---:|---:|---:|---:|
|三个截止均相同|Full|24/24|0/0/0|24/24|0|13.96 (24)|
|窗口结束|TelSift|15/24|8/0/1|23/24|13.065|762.05 (15)|
|结束后 5 秒及最终|TelSift|24/24|0/0/0|24/24|0.188|1004.43 (24)|
|三个截止均相同|周期守卫|15/24|8/0/1|23/24|11.658|520.85 (15)|
|三个截止均相同|仅事后移除新增迟发点|15/24|8/0/1|23/24|13.065|762.05 (15)|

以 T=800000 bit/s 为基准，深度 D=max(0,1−最低值/T)。G0、G1、G2、G3 以 10%、30%、50% 分界。全部 B 窗实际最低值均在 (400000,560000] bit/s，因而严重退化（D≥30%）召回与本批正确分级比例相同，不是两项独立收益。守卫最终估计分布为 G0 两窗、G1 六窗、G2 十五窗、未知一窗。G0 可包含浅违约，违约标志另见逐窗表。

|最终正确数|B1|B2|B3|短谷|持续谷|
|---|---:|---:|---:|---:|---:|
|Full|8/8|8/8|8/8|12/12|12/12|
|TelSift|8/8|8/8|8/8|12/12|12/12|
|周期守卫|6/8|4/8|5/8|3/12|12/12|
|移除新增迟发点|5/8|5/8|5/8|3/12|12/12|

- 配对看，窗口结束时双方同时正确 14 窗，各自独对 1 窗，另 8 窗均未答对。最终双方同时正确 15 窗，仅 TelSift 正确 9 窗，无反向变化。比较完整 TelSift 与移除迟发点的同一批记录，最终也是 8 窗由低估转对、1 窗由未知转对，无反向变化。两组比较的窗口身份不能混同。B2 第 3 窗在结束时两法均无记录，TelSift 后续补齐，守卫仍未知。B2 截止的开放段未强制补发。
- 事后时序核查显示，TelSift 新确认的 9 窗都在窗口结束后约 201–497 ms 首次查到合格点。双方最终均确认的 15 窗中，守卫 15 次先被查到，守卫与 TelSift 的中位延迟分别为 520.85、762.27 ms。延迟起点为原始首次达到 30% 深度的观测；“结束后”另以窗口右边界为起点。首次命中是实际可见时间上界。未确认者不进入延迟中位数，不能孤立比较不同命中集合。
- 最终历史查询线 400/560/720/800/880 kbit/s 的真阳性分母分别为 0/24/24/24/24。TelSift 命中 NA/24/24/24/24，守卫 NA/15/21/23/23。无阳性时召回 NA。各线相关，不能合并。真实样本子集不会高估深度，不能由此证明告警精确率优势。
- A 仅单验，4 窗真值分布 G0/G1/G2/G3 为 2/0/1/1，两法最终均正确 4/4。深度 MAE 守卫 0.016、TelSift 1.039 个百分点。不能与 B 拼样本。

## 写作边界

仅对原现场数据做探索性历史查询。三条 B 输入各 8 窗，短谷与持续谷是事后分层。这里直接取窗内最小样本，与旧表在真实最低点时刻求插值误差的指标不同；原 SLA 边沿可见与达到更深退化的确认也不同。移除迟发点是记录删除诊断，未改变发送策略。未做预算筛选、同成本推断或独立显著性检验。没有核实的稳定业务参考值，跳过可选相对退化。

**Suggested wording.** In an exploratory query over 24 predefined windows from three mixed-traffic traces, both policies confirmed a degradation of at least 30% below the experimental threshold in 15 windows by window end. Five seconds later, TelSift had confirmed all 24, while Threshold-Guarded remained at 15. Removing deferred records retrospectively reduced TelSift's count to 15. The guard confirmed all 15 jointly confirmed windows earlier. All reference minima fell in the same severity band, limiting conclusions about multi-grade discrimination.

## 复算与表格

Linux 项目根执行 `python3 -B w9/analyze.py`，或解包后执行 `python3 -B analyze.py /path/to/telsift-e2e`。只依赖 Python 标准库及 protocol.md 所列原始输入。原件须按字节匹配；包内不含内部地址和原始日志。checks.txt 记录核对结果。windows.csv 逐窗，grades.csv 分级与严重确认，confusion.csv 行为真值，thresholds.csv 查询线，paired.csv 与 marker_effect.csv 方向均为对照到完整 TelSift，timing_posthoc.csv 为追加时序诊断。汇总先筛 group=B_all、kind=all，不能与分流分层重复累计。FN_known 不含未知正例，unconfirmed 含未知正例。NA 表示不适用或无估计。
