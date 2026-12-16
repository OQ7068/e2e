# TelSift 混合成本补测 · 最后九次单策略重放

作者授权后在 /usr/mywork/telsift-e2e 执行。先看 supplement/NOTES.md。只需运行现成脚本，不改算法和预算，不新增真机质量场景。不重复 A、不生成新流、不跑新种子、不修原监控。仅本机 minikube 的 telsift-exp。旧数据保持原样。

```bash
cd /usr/mywork/telsift-e2e
export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
"$KUBECTL" --context=minikube -n telsift-exp get pods,jobs,pvc
python3 -B supplement/replay.py
```

确认 pilot-pg Ready、PVC 已绑定、无其他实验在跑，离线检查 PASS 后执行一次：

```bash
python3 -B supplement/replay.py --run
```

这是前台长任务，允许至少 45 分钟。终端工具首次返回 session_id 只是还在执行，不要再启动。使用长等待，避免密集轮询。无需定时自动化。预计净输入 30 分钟，含启动约 34–38 分钟。脚本开头打印 results/mixed-cost-时间戳，内有 status.json、specs.json、每轮日志和 resources.csv。每轮原始结果在 results 下对应 run 目录。以 complete 和 9 个通过为完成条件。失败自动停止，保留已完成结果；不要直接重启整批。原 short/run.py 沿用旧身份检查，如因 UE 会话变化中止，报告给作者，不擅改源身份或重采。当前是历史输入定时重放，非实时采集。

完成后核对 18 行（每个方法全程 800 点、稳态 700 点各一行）。按 B1/B2/B3 各自对 Full、Guard 比较 TelSift 的 TX、正文、CPU、写入，百分比 100×(1−Tel/对照)，逐流列值及范围，单列全程 RSS 和逻辑行字节。每个输入每方法一次，不作重复显著性推断。B1 FGT、B2 GTF、B3 TFG。以原始输入的观测时间评价质量；新释放时间只供系统开销分析。简短附记到 comnet/LINUX_STATUS.md，打包本批结果和代码给作者，不含密钥或集群配置。
