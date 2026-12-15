"""Discover UPF Pods on the host, run an isolated one-shot Job, verify identity."""
import json, os, subprocess, hashlib
from pathlib import Path
from datetime import datetime, timezone

root = Path(__file__).resolve().parents[1]
out = root/'results'/datetime.now(timezone.utc).strftime('probe-%Y%m%d-%H%M%sz')
out.mkdir(mode=0o700)
def kubectl(*args, ns='telsift-exp', data=None):
    return subprocess.run([os.environ.get('KUBECTL','kubectl'), '--context=minikube', '-n', ns, *args],
                          text=True, input=data, check=True, stdout=subprocess.PIPE).stdout
def discover():
    pods = json.loads(kubectl('get','pods','-l','nf=upf','-o','json',ns='open5gs'))['items']
    targets = []
    for pod in pods:
        meta, status = pod['metadata'], pod['status']
        containers = status['containerStatuses']
        if 'deletionTimestamp' in meta or not all(c['ready'] for c in containers):
            raise RuntimeError('UPF unavailable')
        targets.append(dict(pod=meta['name'], uid=meta['uid'], ip=status['podIP'],
                            restarts=[c['restartCount'] for c in containers]))
    if len(targets) != 2:
        raise RuntimeError('Expected two UPFs')
    return sorted(targets, key=lambda t:t['pod'])

targets = discover()
code = (root/'scripts/probe.py').read_text()
container = dict(name='probe', image='your-registry/monarch-kpi-calculator:latest', imagePullPolicy='Never',
                 command=['python3','-B','-c',code,json.dumps(targets)],
                 securityContext=dict(runAsNonRoot=True, runAsUser=65534, allowPrivilegeEscalation=False,
                                      readOnlyRootFilesystem=True, capabilities=dict(drop=['ALL'])),
                 resources=dict(limits=dict(cpu='200m',memory='96Mi')))
pod = dict(restartPolicy='Never',automountServiceAccountToken=False,enableServiceLinks=False,
           securityContext=dict(seccompProfile=dict(type='RuntimeDefault')),containers=[container])
job = dict(apiVersion='batch/v1',kind='Job',metadata=dict(generateName='upf-probe-',namespace='telsift-exp'),
           spec=dict(backoffLimit=0,activeDeadlineSeconds=60,ttlSecondsAfterFinished=300,template=dict(spec=pod)))
manifest = json.dumps(job,indent=2)
(out/'job.json').write_text(manifest)
name = kubectl('create','-f','-','-o','name',data=manifest).strip()
print(out,name,flush=True)
try:
    kubectl('wait','--for=condition=complete',name,'--timeout=70s')
finally:
    logs = kubectl('logs',name)
    (out/'raw.jsonl').write_text(logs)
if discover() != targets:
    raise RuntimeError('UPF identities changed')
rows = [json.loads(line) for line in logs.splitlines()]
summary = dict(job=name, sha256=hashlib.sha256(logs.encode()).hexdigest(), samples={})
for t in targets:
    r = [v for v in rows if v['uid']==t['uid']]
    if [v['seq'] for v in r] != list(range(16)):
        raise RuntimeError('Incomplete probe')
    summary['samples'][t['pod']] = dict(count=len(r),seids=sorted({c[1] for v in r for c in v['counters']}),
                                       span_s=(r[-1]['start_ns']-r[0]['start_ns'])/1e9)
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
