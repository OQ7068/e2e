from pathlib import Path
import json, platform
import numpy as np
import pandas as pd
from frozen.reference.config import PEARLConfigBuilder
from frozen.reference.pearl import PEARLSampler
from frozen.reference.baselines import ThresholdGuardedPeriodicSampler

x = pd.read_csv(Path(__file__).parent/'frozen/reference/s1_receive_bytes.csv').value
sampler = PEARLSampler(PEARLConfigBuilder.build_config('throughput', kappa=.85, sla_limit=5e6))
sampler.delta_calm = 0.10317382812500003
records = sampler.sample_stream(x)
guard = ThresholdGuardedPeriodicSampler(sla_limit=5e6, sla_direction='lower', heartbeat_max=5)
counts = dict(inputs=len(x), telsift=len(records), deferred=int((records.export_index > records['index']).sum()),
              closures=len(sampler.marker_commits), guarded=len(guard.sample_stream(x)))
expected = dict(inputs=7000, telsift=1377, deferred=131, closures=315, guarded=1427)
ok = counts == expected and bool((records.export_index >= records['index']).all())
print(json.dumps(dict(passed=ok, counts=counts, expected=expected, python=platform.python_version(),
                      numpy=np.__version__, pandas=pd.__version__), indent=2))
raise SystemExit(0 if ok else 1)
