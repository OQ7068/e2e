# TelSift 端到端实验 · 起步环境

主机目录 /usr/mywork/telsift-e2e 保存冻结参考、调度脚本、部署清单和结果。frozen 来自 comnet/TelSift-Linux.zip，SHA256 为 0233d3926476002f4843442f9c371e0acaca865e5a6419987b977b5d350e1f64。不要在其中修改算法。运行前从本目录检查参考文件。

```bash
cd /usr/mywork/telsift-e2e
sha256sum -c frozen.sha256
python3 -B frozen/smoke.py
python3 -B check_reference.py
```

## 集群

仅在本机 minikube 运行。已有 open5gs 提供指标，monitor 保留全量观测。telsift-exp 已创建，重建环境时若不存在才执行下方 create。

```bash
export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
"$KUBECTL" --context=minikube get namespace telsift-exp
# "$KUBECTL" --context=minikube create -f deploy/namespace.yaml
python3 -B scripts/run_probe.py
```

主机按 nf=upf 发现两个 Ready Pod，记录 UID、地址、重启数并在结束复查。短任务使用本机已缓存 KPI 镜像的 Python 运行时，不拉取镜像，不挂载 API 令牌或主机卷。每秒依次读取两个实例的 N3 SEID 计数器，共 16 轮。Job 限时 60 秒，设置完成后 300 秒自动回收。results/probe-* 目录名按 UTC，job.json 为请求清单，raw.jsonl 包含请求起止 Unix 纳秒及原始读数，summary.json 为采集核查。脚本仅用于当前双 UPF 布局，单次短测不能证明速率更新周期或业务归属。

后续将采集和发送放在实验命名空间，接收器和 PostgreSQL 分 Pod，数据库单独申请存储。先保留本地文件，不占用 monitor 或 monarch 数据卷。集群默认 standard 回收策略为 Delete，建库前要确定数据保留方案。命名空间用于资源分组，未配置强制网络隔离。

## 进程内保留策略 · 2026-12-15

部署边界是源侧遥测采集器内部。每个 UPF 实例只请求一次 /metrics 就能产生多个 SEID 和方向的观测。计数校验、增量和时间归一化后，将 Point 直接交给 retention.py 的 observe。返回的零至两条记录才应进入正式的序列化、批量与网络发送步骤。候选保存原始 Point 和已发送标志。每流单写者，截断直接释放状态。未来长驻模式须按会话代次分流并回收离线流。当前短任务按 Pod UID、方向、SEID 分流，缺口或重置重新开始，不处理无可见中断的同 SEID 重用。

此处为自建源侧采集器，未修改 Open5GS、Prometheus 或 KPI engine。采集器部署在单节点集群内，增加实验旁路抓取成本。独立算法 RPC、全量流中转与每 UPF 一个 sidecar 都不需要。正式单策略测量只启用一个策略。下面是校验模式，三路共用一次观测，所有局部输入输出写入诊断日志，尚未向接收库发送。日志和三路并行资源不能用于报告正式开销。

从工程根目录执行。最后两行会产生短时采集任务及 40 个集群内 ICMP 探测包，并校验新结果。

```bash
python3 -B check_online.py
export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
python3 -B scripts/run_collector.py --inline
python3 -B audit_live.py "$(ls -dt results/inline-* | head -1)"
```

运行记录见 results/online.json 及 results/inline-20261215-03221797276136z/。最初运行命令为 scripts/run_probe.py --inline，随后原样保存为 run_collector.py 并恢复第一轮脚本。Job 清单内保存实际执行代码和参数。每 200 ms 一轮，仅作路径诊断，实验下界 100 原始单位/秒，没有校准。进程内控制器使用标准库标量运算，math.exp 与 NumPy exp 可能有末位差异，须对每个正式输入复核。主机微基准使用 process_time_ns，仅计预构造 Point 上的控制器调用，9 轮中位数，不含采集、打点、传输或数据库。与论文旧版批处理计时口径不同。

## 2026-12-15 下午更新

先读 [预验收结论](PILOT_REPORT.md) 与 [操作和计量说明](pilot/README.md)。早期独立采集脚本仅作历史定位；当前导出、接收、查询、回放及一致性核验入口均位于 pilot/。未启动正式实验。
