# W9｜已知窗口严重程度查询分析约定

在本次计分前写入。已知此前部分最低点和迟发汇总，属于探索性复核。只读 12 月 16 日交接对应的 short-batch-1215145844 现场 A、B1–B3，不选参、不配平、不排除失配流。仅使用本文件列出的现场数据，核验原短版 ZIP 中相应成员。A 单独核验。B 逐条及三流合计，24 个原定窗口，短/持续各 12 个仅作事后分层，不当成独立重复。

## 取数

按 quality_v2.py 的 config.start 纳秒原点、相对秒和左闭右开区间，起点至少 warmup_points × 0.25 s。A 自 −1 秒按原 phases 还原并合并相邻低段。核对索引表、各窗点数、首次最低索引和值。按 run/method/idx 检查 send、db、watch，重复记录需一致，取最早导出步与首查 visible。Full 原始观测作真值，Full 入库作为单独查询对象。迟发定义为首次导出步大于观测步；用 episodes 复核。B2 开放段不补发。

## 查询与计分

窗口内仅从原时间合格的实际记录取最小值，不给估计器真值时刻，不插值。截止为窗口右端、右端后 5 秒、最终有记录的 watch.visible。有限截止相对秒换算纳秒向下取整，含等号。watch 只记有命中的轮次，以末次实际命中保守界定随访，越界右删失。完整随访无记录为 unknown。首查为可见上界，不用提交时间替代。

T=800000 bit/s。D=max(0,1−min/T)，G0 至 G3 依次以 10%、30%、50% 为含下界分界，等价于 min≤720000、560000、400000，避免浮点边界差。违约另按 min≤T。主指标为最终分级正确数/可随访总数，unknown 不得分。逐截止列低估、高估、未知、覆盖、四乘五混淆矩阵和已知窗深度绝对误差均值（百分点）。原始子集若高估则停止检查。

严重以 min≤560000 为准。真阳性窗口总数 P=TP+已知 FN+未知正例，召回 TP/P。每个截止在窗内查首次合格记录，延迟起点为原始首次达标观测，终点为首查命中，按命中窗报中位、最大毫秒；未确认数 P−TP。零分母或无命中相应指标 NA。另报配对同对、单方对和均错。单档分布不改阈值。

## 补充

只从 TelSift 已有记录去掉新增迟发点，保留同批即时点，按“移除后 → 完整”逐窗核对变化，不能当独立消融。最终历史下界取 0.5/0.7/0.9/1/1.1 × T，分别统计 min≤线；各线相关，不合并。子集不会制造假阳性，不作精确率优势解释。不另做插值或相对退化，现场输入无独立核实的稳定业务基准。无显著性推断，不引入其他批次成本。

## 输入 SHA256（相对项目根）

```text
4846a924e6c765d1a25c5ccc2f272818982766dcc28a27d3cc66ba92920ac6ce  W9-Linux.md
dd925d08642ff1e4a771478e53c4511ce139eef6a953012c7a47c1c70e9010a2  windows-handoff/INDEX.csv
4d2cf4ecb27574b98ea4574c68ab2636515f1f01a3f3ae302e0360069fa3b53e  windows-handoff/METHODS.md
74e1b281fd2047e8cd7472a59fa1a84d58f1be788793e4fcd4e164cfdcbf6cff  windows-handoff/01-live/window-minima.csv
47c9e3d9d0ed1398c0c02e788348ba9e3b0b9060b38093d55d2272bc181c8f3c  short/quality_v2.py
74e1b281fd2047e8cd7472a59fa1a84d58f1be788793e4fcd4e164cfdcbf6cff  results/short-batch-1215145844/window-minima.csv
0f72c0c77767999dd440f0166d6778d86cf8aa0c66db40f3006a321f2ee0f332  results/short-batch-1215145844/TelSift-短版交接.zip
80e4b23ff49365ebcf8d4374656a52b1fa72e6679d5c2f88c1d01bb82359ca45  results/short-1215145844-a/config.json
232018a10c9c4221ac2e8d09469b4bd97a482c55128a82650589096d4856e34e  results/short-1215145844-a/send.jsonl
dfab958d31f46025eedd1fb52ab7755a7221b20c955ecd6cedbdedacba6d8a20  results/short-1215145844-a/db.json
bf756f124d7f77eb223913ce4ca39cecaea4716d9a2573e905ffa44dc672b3c5  results/short-1215145844-a/watch.jsonl
7c554230a1cdeada408079dffc5a3338bc8e9fe692076a596aba87984e71b579  results/short-1215145844-a/episodes.json
6d468cee4f9e0e3e56423c1fdeb73b82afdc2708c3d10c9494b53637fc4b0ccb  results/short-1215145844-b1/config.json
b588b12184312508c9d3c33258a98fe676f0d025ddf1ca81ae7579ffa295fd38  results/short-1215145844-b1/send.jsonl
2695d1ab302e830149c2e3247b01dcc940b1c18309a0c3b6c8e6a9656ebeaa75  results/short-1215145844-b1/db.json
d6e3a068f876005a244a6e8768989b9c94ea65beaf77dbe7c074f47dc56b4501  results/short-1215145844-b1/watch.jsonl
fe80c7221ca5d6a1b0dccbce040c544297a910658149df80ca0f56cd69035cee  results/short-1215145844-b1/episodes.json
222f4ee1d58c2d934b9b23f176a1d7a36c5e7918f6749c39a677f72ba3401def  results/short-1215145844-b2/config.json
42e33095de14ef1291b15e8a8a0f2abb4cd4171be8a3c3c52c0df3f86456e306  results/short-1215145844-b2/send.jsonl
9a53c884786b6ceaf6dbec47e6e5efc6787fc9e248e4c6d69bcfbc17deefcad3  results/short-1215145844-b2/db.json
a6548f3cb236ddc5d309c3c33ac41eb646bd56abef252067ca960511724018be  results/short-1215145844-b2/watch.jsonl
84bde546d53a714c481b96d9bcf9fec3afa5c821fc5995ea3203f112214894f4  results/short-1215145844-b2/episodes.json
c71ed54c61348ac7ebc20ffa2a647a96ede1b68d54b6820ba43c03a87ba62921  results/short-1215145844-b3/config.json
cf0a4e6e40ab61afe64310d50bab08cb5664784ede1f47b5582bad168d664702  results/short-1215145844-b3/send.jsonl
f1b9eaafafb260b8c33a54159572cd88d8b41195ba53c4af818e7d607f0dada3  results/short-1215145844-b3/db.json
abcc98c8360346d2f47bae015afe21f6f4a2701ea5eaa9d6592ec1d07e2c2dfd  results/short-1215145844-b3/watch.jsonl
3b6d70e599262c3114adede8a18301161d044cab4ae773989a3e73cb32195fb0  results/short-1215145844-b3/episodes.json
dda220271a53cc3f16c383f044dfc488e8928b8327332843b6a79147ef4d2c69  results/short-1215145844-a/phases.json
45514306b9dc6084775a463fedefafa08f8f487a40711ef18e38a9bd351cbad3  results/short-1215145844-b1/plan.json
be0ac159db61b99b25853e50ebb5887ab8b37adccb5c5b86e2a0b111057ab9d5  results/short-1215145844-b2/plan.json
1755c97585867fe2638cb4cadf663ef79c87735e3d7c5e7f618e5e0466eddacd  results/short-1215145844-b3/plan.json
 ```
