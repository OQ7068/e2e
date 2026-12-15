# TelSift 实验环境预验收

截至 2026-12-15，仅用于先导测试。命令从 /usr/mywork/telsift-e2e 执行，使用正常模式 Python，禁止 -O，核验脚本依赖断言。集群限本机 minikube，工作目录和 Kubernetes 资源分别在 telsift-e2e 和 telsift-exp。调度端需 docker 与 kubectl 权限。postgres:16-alpine、python:3.10-slim、networkstatic/iperf3:latest、telsift-dbclient:pilot 使用本机缓存，实际内容标识见 results/pilot-images.txt。先导库 pilot-pg 为单 Pod，卷 pilot-db-v1 为 Retain，仅集群内访问，凭据不写入日志。进程重启由 kubelet 管理，Pod 若被删除需重新创建。仅在本机实验环境使用，命名空间本身不提供网络隔离。

## 可复跑入口

已建库，后续运行无需重装。重建客户端镜像可用 docker build --pull=false -t telsift-dbclient:pilot - < pilot/Dockerfile。数据库初始化脚本 python3 -B pilot/cluster.py 只用于该实验命名空间。重建或会话变化后须重新验证路径，再更新绑定的 Pod 身份和 SEID。禁止使用旧映射拼接新会话。

```bash
export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
python3 -B pilot/path.py
python3 -B pilot/run.py check
python3 -B pilot/run.py fixture
python3 -B pilot/run.py live pilot/candidate.json
```

每次运行会打印新目录。以下 d 替换成实际的 live 目录。replay 默认按源间隔，PILOT_SHORT=1 仅取前 160 点进行仪表核验。fixture 使用 s1 前 1200 点和 10 ms 加速间隔，仅用于迟发及队列压力自检。原时间保留在 frozen/reference/s1_receive_bytes.csv。所有真实回放都保留源点和释放时间。

```bash
d=results/pre-live-1215132051
python3 -B pilot/audit.py "$d"
python3 -B pilot/visibility.py "$d"
python3 -B pilot/episodes.py "$d"
PILOT_SHORT=1 python3 -B pilot/run.py replay "$d" tel
```

对 replay 新目录执行 audit.py、visibility.py、resources.py。check 目录用 check_db.py。pilot/persistence.py 会优雅停止并等待 kubelet 重启本实验专用 PostgreSQL 容器，仅空闲时运行。原始批处理与逐点一致性入口见上层 README.md。默认 400 点、0.25 秒，送入容器的代码和配置有命令行长度限制，不要直接嵌入长时间原始 CSV。

## 数据来源和实验边界

- path.py 复用 UE1 网络命名空间，客户端清除 capabilities 并显式绑定 uesimtun0，不修改路由，目标为现有 iperf3 服务端 Pod。双向 1 Mbps UDP 测量仅用于映射。依据本机实测，UE1 上行读 UPF1 N3 in 的 2895 序列，不沿用 KPI 标签。按两次请求中点的时间差计算 8ΔC/Δt，单位 bit/s，包含内层 IP 开销、同会话背景流量和控制流量，不能等同于应用净载荷。
- 业务源 load.py 与 UE1 共用网络，以一个 UDP 套接字向独立 sink 发送 1000 字节载荷，按 phases.json 的持续秒数、每秒包数改变节奏。相比反复启动 iperf3，减少阶段间重连。运行中流量降低是受控阈值穿越。第一阶段提前 1 秒启动，400 个速率点需要 401 个原始计数。阈值 800000 bit/s 仅为实验下界。守卫和 TelSift 同方向同阈值。100 点预热阶段单列，状态连续，后 300 点计分。
- 进程内策略之后是每方法独立的 64 槽有界队列、持久 HTTP 连接、一个决策一个 JSON 请求（1 或 2 点）、2 秒超时、一次重试。接收进程逐批事务，唯一键 run/method/stream/idx，重复一致时幂等，冲突整批回滚。每方法独立接收 Pod、数据库表按键隔离。额外诊断信息不写入线上记录。出现异常、拒写、重试、漏点或丢弃时 audit.py 不会让该轮直接通过，保留失败文件。
- 所有 Pod 同主机，使用 Unix ns。20 ms 独立连接轮询返回首次命中上界，误差含轮询等待，不能据此对比亚毫秒领先。真实越界的时间基准是离散观测时刻。episodes.json 的 before_hit 和 after_hit 使用当时可查记录、按时间插值和末端保持，after_without_marker 只移除该历史点，同批恢复点仍在。若同轮查询还有其他点，列在 same_poll_new_indices。audit.json 中 delayed 的局部窗口另从前一个锚点算到闭合。两类窗口不可混用。
- live 的三路同源用于质量和可见性。分方法 replay 用独立发送 Pod 的 eth0 单向 tx_bytes；整个运行含启动预热、TCP 控制包及少量接口背景，不加总宿主 veth；并列 HTTP body、CPU 累计时间及进程峰值 RSS。CPU 含通用诊断开销，查询和数据库进程单独，不归为接收器。物理存储不由条数外推。

## 预先界定的正式实验规则（未运行）

1. 固定 pilot/candidate.json，主档约 80%，业务阈值 0.8 Mbit/s，低于或等于阈值为越界。先验证隧道、IP、UE 会话、Pod UID、SEID 和方向；不满足则暂停并重新核实。正式输入用新的在线采集，不能将预检文件纳入主表。建议保留相同类型的稳定、分段渐变、阈值附近波动、短低谷、持续低谷和恢复，预先固定可复现时序。若只复用同一脚本，结论只适用于该脚本的重复运行。
2. 按 100 点预热后统一计分，同时给出全程记录和成本。实时三路接收端核对每条记录的值、观测时刻、首次导出、查询命中，越界与恢复分列。只按观测点判断状态，不使用故障检测准确率措辞。近阈值按 ±10% 选点，SMAPE 使用论文分母，线性插值，端外保持。迟发案例按最早有新增历史点的完整区间选，列全部合格区间，不能择优。样本不足时列原始时延。预算差超过 1 个百分点照报实得值，取消严格同预算的表述，禁止事后选参或排除负结果。
3. 后续如开展正式系统成本测量，保存同一源哈希，三策略分开定时重放，在独立发送 Pod 上测全程计数。顺序依次 FGT、GTF、TFG、TGF、GFT，F 全量、G 周期守卫、T TelSift。首三轮平衡顺序，五轮不能完全平衡。每轮给出各值与配对差、离散程度。重复测量表征系统波动，不增加独立故障或业务场景样本量。禁用 PILOT_SHORT，正式数据独立命名并固定代码哈希。当前未建立自动正式轮次任务。
4. 出现跨重启、会话重建、原始缺口、计数回退、接收拒写、未查到、重试或积压时保留日志并标记。未查到和未闭合不能当作零延迟。用本机数据库原始行数、逻辑行字节、发送正文和发送 Pod TX 分开报告，不宣称物理磁盘或整套系统节省比例。

可离线执行 bash pilot/recheck.sh 重算验收汇总，故意排除已明确失败并留档的首次加速测试。results/pilot-summary.csv 全是先导数据。

## 双窗口资源计量更新

在最新 replay 脚本中保留全程起止读数，并在预热结束后、下一个点预定释放的 30 ms 前确认所有发送队列未完成任务数为零，再读取发送 CPU 和 eth0 TX。接收 CPU 从最后一笔预热提交后的进程累计读数开始算，包含后续等待及服务成本。队列未清空时不延迟下一点凑数，直接判该轮无效。峰值 RSS 仍为整个进程峰值，不能减去预热峰值来声称稳态 RSS。客户端与接收器原始日志保留每个时间戳。第一轮计量预检未设置分界，第二轮增加分界后另验。PG 行字节快照取于首次持久性检查后，后续新增仪表预检另存。
