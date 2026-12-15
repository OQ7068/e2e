"""Offline audit and controller-only CPU timing. No transport or DB."""
import json, random, time, statistics
from pathlib import Path
import pandas as pd
from frozen.reference.config import PEARLConfigBuilder
from frozen.reference.pearl import PEARLSampler
from frozen.reference.baselines import ThresholdGuardedPeriodicSampler
from retention import Point, Full, Guarded, TelSift


def verify(name, cfg, series):
    reference = PEARLSampler(cfg)
    frame = reference.sample_stream(series)
    expected = sorted((e,i,v) for i,v,e in frame.itertuples(index=False, name=None))
    guard = ThresholdGuardedPeriodicSampler(cfg['sla_limit'],cfg['sla_direction'],5)
    baseline = list(guard.sample_stream(series).itertuples(index=False, name=None))
    online, periodic = TelSift(cfg), Guarded(cfg,5)
    events, commits, guards = [], [], []
    for i,v in enumerate(series):
        p = Point(i, i*1234567+567, v)
        for q in online.observe(p):
            if q.timestamp_ns != q.index*1234567+567 or q.index>i:
                raise ValueError('timestamp mismatch')
            events.append((i,q.index,q.value))
        if online.commit is not None:
            commits.append(online.commit)
        guards.extend((q.index,q.value) for q in periodic.observe(p))
    for label,a,b in [('records',events,expected),('commits',commits,reference.marker_commits),
                      ('guard',guards,baseline)]:
        if a!=b:
            raise ValueError(name,label,len(a),len(b),next(((x,y) for x,y in zip(a,b) if x!=y),None))
    return dict(inputs=len(series),kept=len(events),deferred=sum(e>i for e,i,v in events),
                commits=len(commits),guard=len(guards),mismatches=0)


def bench(points, cfg):
    factories = {'full':Full, 'guarded':lambda: Guarded(cfg,5), 'telsift':lambda: TelSift(cfg)}
    times = {k:[] for k in factories}
    for trial in range(10):
        names = list(factories)
        for name in names[trial%3:] + names[:trial%3]:
            observe = factories[name]().observe
            start = time.process_time_ns()
            for p in points:
                observe(p)
            elapsed = time.process_time_ns()-start
            if trial:
                times[name].append(elapsed / len(points) / 1000)
    return {k:dict(median_us=statistics.median(v),runs_us=v) for k,v in times.items()}


if __name__ == '__main__':
    s = pd.read_csv(Path(__file__).parent/'frozen/reference/s1_receive_bytes.csv').value
    cfg = PEARLConfigBuilder.build_config('throughput',kappa=.85,sla_limit=5e6)
    cfg['delta_calm'] = 0.10317382812500003
    results = {'s1':verify('s1',cfg,s)}
    rng = random.Random(713)
    for direction in ('lower','upper'):
        c = dict(cfg,sla_direction=direction,sla_limit=1.)
        for label,tail in [('restart',[1.,1.001,.999,2.]),('cutoff',[1.,.9,.7,.5]),
                           ('ties',[.99]*24+[2.]*15),
                           ('random',[rng.choice([0.,1.,2.,1.,rng.random()*2]) for _ in range(5000)])]:
            name = direction+'_'+label
            results[name] = verify(name,c,pd.Series([2.]*100+tail))
    results['controller_cpu'] = bench([Point(i,i,v) for i,v in enumerate(s)],cfg)
    print(json.dumps(results,indent=2))
