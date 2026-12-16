# Suggested text for the Windows revision

## Methods and results for §6.3

In a separate single-node Kubernetes test, we varied the number of synthetic telemetry source Pods from two to four to eight and back to four and two, then recreated one Pod under the same name. Each stage lasted approximately 40 s after readiness. The collector maintained state per namespace, Pod UID and metric, retiring a stream after three consecutive absences from successful discovery snapshots taken approximately once per second. All nine stream states were reclaimed within 2.18–3.30 s of their respective deletion requests. The surviving control stream had a maximum sampling gap of 251.55 ms at a nominal 250 ms interval. Both generations of the recreated Pod independently completed the 100-sample warm-up. Across 3,955 observations, the receiver returned all 1,775 expected records. One pending representative was discarded when its source retired with an open episode. Initialization accounted for 53.61% of HTTP body bytes in this run, illustrating the cost of short stream lifetimes.

## Figure caption

Monitoring source turnover on a single Kubernetes node. (a) Ready synthetic sources and retained controller states, including the three-snapshot retirement grace period. (b) HTTP body bytes attributed to the first 100 observations and subsequent observations of each Pod UID. The two p1 entries denote successive generations under the same Pod name. One kB equals 1,000 bytes.

## Optional reviewer response

**R1-3.** We supplemented the Open5GS export and ingestion evaluation with a separate Kubernetes lifecycle test using synthetic source Pods and an isolated in-memory SQLite receiver. A second database connection polled for visibility. Per-UID export indices and stored values agreed with fresh-controller replay throughout the run. All nine states were retired and the final registry was empty. This test evaluates collector state management. Its scope excludes 5G network-function autoscaling and production-scale workloads.

**R1-5.** We now specify how retirement affects pending evidence. An open episode is marked as truncated, and an uncommitted representative is discarded. This occurred once in the lifecycle test. All 157 previously exported deferred records were verified at the receiver. The result distinguishes delivery of committed evidence from potential loss at stream termination.

## Editorial note

Keep the synthetic lifecycle results separate from the UPF/PostgreSQL results. The p1 generations did not overlap in the registry. The startup share describes observed bytes and does not estimate the savings of disabling warm-up.
