# TelSift short experiment

Run from /usr/mywork/telsift-e2e with normal Python, numpy, pandas and matplotlib.
Set KUBECTL to the minikube kubectl binary. The local cluster, Docker and UE network
must match the verified identity. The batch stops on any failed check. It never
retries a formal task automatically. Use a new batch manifest and run names for
an explicitly justified replacement. Preserve the original failed directory.

The manifest freezes the experiment code and candidate before execution. The
postprocessing script report.py is separately hashed in report-summary.json.
For the original batch, manifest.json and batch.log record the initial attempt.
The initial address check stopped after A. amendment-1.json records the
postprocessing correction, and resume.py continued without repeating A.
The corrected fresh-batch entry point is short/run_batch_v2.py.
For a new batch, prepare a fresh copy of the manifest with unique run names,
source paths and plan paths, and recompute its hashes after reviewing changes.

    python3 -B short/preflight.py
    python3 -B short/run_batch_v2.py results/SHORT_BATCH/manifest.json
    python3 -B short/report.py results/SHORT_BATCH

Source observations and replay release timestamps are retained separately.
Online quality uses the Full first-visible upper bound for each observation and
the latest eligible visible index. Offline interpolation uses stored observations
and endpoint hold. The window minimum uses the earliest tied Full observation.
Traffic rate plans use a 50 ms left-endpoint grid and fractional packet carry.
CPU includes process instrumentation. TX includes interface overhead and small
background traffic. PostgreSQL logical row bytes exclude indexes and disk overhead.
RSS is the lifetime process peak. Repeated fixed-input replays describe variation.
