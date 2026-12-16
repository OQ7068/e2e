# §6.3 实验复现

从 telsift-e2e 根目录运行。需要已有本机 minikube、telsift-exp 和 pilot-pg，且身份必须与冻结 B1 一致。脚本只在实验命名空间创建短时任务，临时表随数据库会话结束而释放。旧结果与算法保持只读。

    export KUBECTL="$HOME/.minikube/cache/linux/amd64/v1.32.0/kubectl"
    export OPENBLAS_NUM_THREADS=1
    d="results/section63-$(TZ=Asia/Shanghai date +%m%d%H%M%S)"
    mkdir "$d"
    sha256sum section63/*.py > "$d/code.sha256"
    python3 -Bu section63/run_all_v2.py "$d"
    python3 -B section63/package.py "$d"

首次实际运行使用 run_all.py。点式处理测量完成后，CSMON 汇总代码解包错误使流程停止。保留 status-initial.json 和 processing.log，随后用 processing_blocks.py 与 resume_local.py 继续，未重跑集群及点式测量。run_all_v2.py 修正了该解包错误，供新批次使用。

CSMON 发送预编码块，发送 CPU 排除编码。接收 CPU 的终点含临时表快照读回、尺寸查询和摘要准备，跨方法比较时需考虑这一差异。块正文包含逐点原时间戳及每块尺度与种子。共享基矩阵在内存进程基线中，仅计一次。其逻辑大小为 32768 B，另有可共享的 4096 B 侧投影。增量 RSS 扣除共享基线，低档零增量可能来自页粒度和分配器复用。内存峰值包含检查点准备阶段。
