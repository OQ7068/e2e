from pathlib import Path
import pandas as pd
from reference.config import PEARLConfigBuilder
from reference.pearl import PEARLSampler
x=pd.read_csv(Path(__file__).parent/'reference/s1_receive_bytes.csv').value
m=PEARLSampler(PEARLConfigBuilder.build_config('throughput',kappa=.85,sla_limit=5e6))
m.delta_calm=0.10317382812500003
f=m.sample_stream(x)
assert len(f)==1377 and (f.export_index>=f['index']).all()
print('PASS',len(f))
