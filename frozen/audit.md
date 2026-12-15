# TelSift 实现与论文一致性审计

建议冻结已评估发送器。按运行代码订正定义、命题和配置，不覆盖已存结果。最重要的实质性勘误是命题 2 的最大值区间。以下只给修改建议。

## 证据与范围

在 comnet 目录按顺序运行以下命令。脚本只写本目录。

    python -B revision_episode/consistency/check.py
    python -B revision_episode/consistency/external.py
    python -B revision_episode/consistency/summary.py

独立递推与实际 PEARLSampler 比较每个保留点的原索引、首次导出时刻、取值和每次闭合的候选索引、时刻及是否已发送。另与 review/methods.csv、official_test/quality.csv、review/markers.csv 核对条数和离线近阈值 SMAPE。18 个 PS-005 配置及 68 个外部已匹配配置均通过。逐点比对针对当前代码与独立递推，历史汇总表只用于核对上述两项。另查已有 original_revision_phase1/ablation_85_replayed.csv，30/30 行历史索引和导出时刻一致。本次没有重新训练检测器或重跑所有消融。

six 80 为六流全序列，six 85 为全程运行、后半计分，官方三流各跑两个预算。外部只取已有 Threshold-Guarded 共同成本样本。表内为等权流均值，误差在阈值上下 10% 内计算。在线按即时上报值保持，离线按原时间索引插值。所有回放均核对在线越界布尔状态逐点一致，这项检查不能推出故障检测准确率。changed 按全程保留索引对称差计，retimed 只计共同索引的首次导出时刻差。所有变体固定设置，未重新配平预算。

|PS-005|实际 CR|实际离线误差|实际在线误差|只按原文活动心跳 CR|只换原文漂移分母 CR|仅末尾补发 CR|
|---|---:|---:|---:|---:|---:|---:|
|六流 80|79.971|9.058|6.125|78.845|79.974|79.957|
|六流 85|85.052|12.782|7.626|83.890|84.990|85.019|
|官方三流 80|82.338|3.932|4.721|81.110|82.305|82.319|
|官方三流 85|85.652|4.013|4.509|84.490|85.652|85.633|

## 1 代表点需要限定区间

4_design.tex 第 115、167–177 行写成活动中越界仍保留原候选。实际 samplers/pearl.py 第 290–304 行会重新初始化。仅保留旧候选的对照 preserve 在 PS-005 全部 18 组中未改变任何记录或发送时间，但外部 7003 次有候选的闭合中有 114 次候选身份不同，其中 14 次整段最大点没有被原实现发送。多次命中同一已发记录只算一条。改为保留原候选会新增 14 条、移除 4 条，合计从 39087 到 39097。在线结果不变，离线近阈值误差低于守卫的流数从 30/68 到 31/68。不能据此宣称普遍领先。

真实反例为 5G3E Day 3 的 dl_brate/ue48，27 个近阈值点。保留旧候选时记录从 318 到 321，离线误差从 71.38 到 39.07，在线均为 87.26。该日 38 流离线均值从 26.83 到 25.59。真实局部影响不可忽略。另可用下界阈值 5e6、κ=0.85 的默认吞吐配置验证。输入为阈值的 2 倍重复 100 次，接着为 10、1.001、0.999、2 倍。零起算 102 处越界，103 处恢复。原实现选已发的 102，整段最大点为未发的 101。

建议第 3 节的证据定义、命题 1 的两条延续轨迹、生命周期图、第 4 节及第 6 节相应图说统一采用以下范围。命题 1 可以取无内部重启的两条延续。decision/minimax_heartbeat.tex 已限定内部无强制转移、代表点固定，沿用该限制即可。

> An SLA onset is exported immediately and restarts the representative tracker and calm counter even if the controller is already active. A restart supersedes the previous candidate without committing it. Recovery or a calm exit closes the active interval. A trace cutoff alone triggers no export.

> **Proposition 2 (Exact tracking since the latest initialization).** For a completed interval with a tracker, let \(s\) be its latest initialization index and \(e\) its closure index. At closure, the tracker selects the lexicographic maximum of \((O_i(t),z_i^S(t),-t)\) over \(s\le t\le e\).
>
> **Proof.** Initialization stores the observation at \(s\). No restart occurs in \((s,e]\). Each update compares the incumbent with the current observation, retaining the incumbent on a tie in both scores. Induction through the closing observation gives the stated maximum. A selected record already exported incurs no additional transmission.

4_design.tex 第 134 行删除截断强制闭合。第 158 行及图说改为至多新增一条历史记录。回放用字典去重、排序，常数空间论断限于在线决策状态，候选可附一个已发送标志，不包括回放结果和诊断历史。

## 2 心跳写实际整数规则

对照 pearl.py 第 99–103、308–319 行、config.py、budget_aligned_experiment.py 和敏感性实验入口。第 4 节及 6.1.tex 配置表改用

\[
 H_i^*=H_{\max}-\kappa_i(H_{\max}-H_{\min}),\quad
 H_i=\max(H_{\min},\lfloor H_i^*\rfloor),\quad
 H_i^{act}=\min(H_i,\max(H_{\min},A_i)).
\]

其中 A 为配置给定整数。关键事件重置至最小间隔，其余分支用 \(\min(H_i,\lceil \rho I_i(t-1)+1\rceil)\)。命题 3 的导数写给连续量 \(H_i^*\)，在常规有序上下界下成立。有效整数上界在固定配置下单调不增，允许相等。活动上界可以与普通上界相同。

主六流和官方三流本次全部为 9/9。不能把参数表的 0.5 直接乘有效上界来复现。敏感性扫描单独按其入口计算，默认点可为 9/8。外部和消融按各自预算设置。仅切换普通心跳的连续更新规则，六流 80 的 CR 为 80.167，不能和活动间隔改动混算。

## 3 分母与数值实现

4_design.tex 第 11、34–39、69、158 行删除单独的 last 尺度。漂移仍相对最近即时导出值计算，分母统一为 \(\max(|\mu_i(t-1)|,\epsilon)\)。只换原文分母时六流 80 有 281 个索引差异和 6 个共同点改时，均值变化虽小，逐点复现仍需写明。

> For CPU and latency streams, relative changes below 0.005 set the structural score to zero. The calm test still uses the original normalized instantaneous change. The throughput deadband is zero. The dispersion update uses a lower bound of \(10^{-4}\), and the logistic input is clipped to \([-60,60]\).

附表 actual 为已评估实现。active、normal、drift、preserve、flush、deadband、floor 分别只改变活动心跳、普通心跳、漂移尺度、越界候选处理、末尾补发、结构死区、离散度下限。paper 仅用于组合敏感性检查，沿用流末截断，不是完整原文复现。外部组合设置与守卫的压缩率最大差达 8.06 个百分点，不用于公平排名。以上材料仅供修订核查，正文不必新增变体表。
