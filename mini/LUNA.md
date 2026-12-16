# 给 Luna 的单次执行单

只做 B1 四次定时重放。预计 15–18 分钟。按顺序执行，禁止并行。不要重新选参，不要跑 bench.py 和 pair.py，不改原始文件，不重建集群，不重启 UE。无需持续看日志，可一次等待整个进程结束。

```bash
cd /usr/mywork/telsift-e2e
export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
python3 -B mini/replay.py && python3 -Bu mini/replay.py --run
```

第一条 Python 命令只读校验。第二条在 minikube 的 telsift-exp 创建短时任务并写入 pilot-pg。原 run.py 的会话、方向与身份校验保留。若沙箱禁止 kubectl，请按平台流程申请运行权限。任一步报错立即停下，交回日志和已完成项，避免重复计费。不得绕过身份检查。默认不清理数据库。

运行顺序为 adap、dmp、perf、chg，对应 AdapPF-inspired、DMP、perfSONAR、变化守卫。实际逐点决策，前 100 点全发，随后重置新增控制器。参数来自已冻结 B1 前缀，运行时不计选参开销。每次 800 点，预期全程请求数/记录数依次为 185/185、693/693、564/581、539/539。程序逐次检查工作负载退出、输入值、发布时间索引、重试、丢失、数据库内容和查询命中。调度偏差上限一采样周期，汇报实测最大值。

交付 results/mini-时间戳/summary.json、四个日志、四个关联 results/short-时间戳-x*/ 目录及 SHA256。对照 results/mixed-cost-1215165405/resources.csv 的 b1，逐法列稳态 700 点请求、行数、应用正文、发送 Pod TX、两端进程 CPU。全程数据单列。只做实际工作点成本描述。不要宣称预算一致、统计显著或新增业务场景。无需补其他方法。
