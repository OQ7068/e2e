# TelSift Linux 端交接 · 2026-12-15

请用中文协助我完成 Computer Networks 大修的真机实验。题目为 TelSift: SLA-Aware Telemetry Retention for Cloud-Native 5G Networks。作者提供的截止日为 2027 年 1 月 15 日。Windows 端负责论文和回放，Linux 端负责实际部署。保留标题和已评估算法，论文建议另放 Markdown。仅有本文件时先做环境盘点，写代码前请取配套 ZIP 中的参考实现。

## 第一轮只做环境盘点

有终端权限就只读检查 Linux 发行版、CPU、内存、可用磁盘、Python、Docker 或 Podman、Minikube、kubectl 当前上下文及是否属于实验室测试集群。确认是本地测试环境后检查节点、Pod、服务、Open5GS、UERANSIM、Prometheus 和可用接收后端。不要输出凭据或 kubeconfig。没有终端权限则给我一组精简命令。先汇报可复用组件、缺项、最小部署方案，别改动已有集群或安装软件。

## 目的与优先级

R1-3 原文 “The authors should consider providing an end-to-end experimental evaluation, including the actual telemetry export and ingestion mechanisms, to demonstrate the practical benefits of the approach.”

R1-5 和 R2 还要求区分实时可见与回顾性保留，量化迟发影响。已有 PS-005、PS-032、5G3E 回放、统计和本地计时。真实发送、摄取和远端查询尚未验证。审稿人没有指定必须多机、完整重建核心网或做弹性伸缩。

优先复用 Minikube 上 Open5GS、UERANSIM 产生的 UPF 指标，记录指标定义和单位。先跑通本地采集 → 逐点保留 → 实际网络传输 → 接收写库 → 查询核验。可用同机隔离容器并说明虚拟网络。若原环境不存在，先用定时回放验证真实发送与入库，明确输入来自离线数据。动态实例实验可选，别为此改算法。无需新增切片、5QI 或其他基线。

## 实施约束

- Full Export、Threshold-Guarded、TelSift 使用相同输入、阈值、方向、编码、批量和超时策略，分别运行并重复。守卫与 TelSift 报告实际记录削减率和预算差。记录数减少不直接等于字节节省。
- 核对传输字节、接收与成功写入条数、拒写/重复/漏点、CPU、RSS、可查询延迟，有条件测实际存储。先试迟到历史时间戳能否正确入库。记录观测、首次导出、写入确认、首次可查时间和查询轮询间隔，区分等待闭合与系统延迟。即时点和迟发点分列，跨机须校时。
- reference/pearl.py 中 PEARLSampler 即 TelSift，baselines.py 中 ThresholdGuardedPeriodicSampler 为周期守卫。参考代码是批量回放，另建逐点适配器，按 export_index 发送并保留 index 对应的原时间戳。禁止把按原时间排好的迟发记录提前发出。上线前对照参考输出逐条检查原索引、首次导出时刻、值。批量历史字典不能算作常数在线状态。
- 以实现和 audit.md 为准。越界重置候选，闭合取最近初始化以来的最大点，已发不重复，文件末尾不强制补发。不要改为整段最大值。PS-005 已发布字段仅作代理量，勿盲目差分或标为 B/s。实验阈值不代表商用 SLA。
- 包内 smoke.py 是单流回放自检，仅需要 numpy 和 pandas。在解压目录运行 python3 smoke.py。80% 工作点的 s1 预计 1377 条。参数仅用于回归测试，不照搬给实时指标。包中未包含完整数据集或生产部署程序。

## 两端同步

每轮请更新 LINUX_STATUS.md，写明日期、环境和版本、做过的改动、命令、配置、结果文件、异常、下一步。实测数据与计划分开。把状态文件、脚本和结果表带回 Windows，避免传输账号、密钥或整个集群配置。
