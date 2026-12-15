"""Discover UPF Pods on the host, run an isolated one-shot Job, verify identity."""
import json, os, subprocess, hashlib
from pathlib import Path
from datetime import datetime, timezone

root = Path(__file__).resolve().parents[1]
import sys, time
inline = sys.argv[1:] == ['--inline']
if sys.argv[1:] and not inline:
    raise SystemExit('only --inline supported')
out = root/'results'/datetime.now(timezone.utc).strftime(('inline-' if inline else 'probe-')+'%Y%m%d-%H%M%sz')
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
args = [json.dumps(targets)]
if inline:
    sys.path.insert(0,str(root))
    from frozen.reference.config import PEARLConfigBuilder
    # Diagnostic only, raw counter units per second. No SLA or matched CR claims.
    cfg = PEARLConfigBuilder.build_config('throughput', kappa=.85, sla_limit=100.)
    args.append(json.dumps(cfg))
    code = (root/'retention.py').read_text() + '\n' + (root/'scripts/inline.py').read_text()
container = dict(name='probe', image='your-registry/monarch-kpi-calculator:latest', imagePullPolicy='Never',
                 command=['python3','-B','-c',code,*args],
                 securityContext=dict(runAsNonRoot=True, runAsUser=65534, allowPrivilegeEscalation=False,
                                      readOnlyRootFilesystem=True, capabilities=dict(drop=['ALL'])),
                 resources=dict(limits=dict(cpu='200m',memory='96Mi')))
pod = dict(restartPolicy='Never',automountServiceAccountToken=False,enableServiceLinks=False,
           securityContext=dict(seccompProfile=dict(type='RuntimeDefault')),containers=[container])
job = dict(apiVersion='batch/v1',kind='Job',metadata=dict(generateName='inline-' if inline else 'upf-probe-',namespace='telsift-exp'),
           spec=dict(backoffLimit=0,activeDeadlineSeconds=60,ttlSecondsAfterFinished=300,template=dict(spec=pod)))
manifest = json.dumps(job,indent=2)
(out/'job.json').write_text(manifest)
name = kubectl('create','-f','-','-o','name',data=manifest).strip()
print(out,name,flush=True)
try:
    if inline:
        time.sleep(1)
        kubectl('wait','--for=condition=Ready','pod','-l','job-name='+name.split('/')[-1],'--timeout=15s')
        endpoint = kubectl('get','endpoints','iperf3-server','-o','jsonpath={.subsets[0].addresses[0].ip}',ns='open5gs')
        time.sleep(23)
        started = time.time_ns()
        ping = kubectl('exec','deploy/ueransim-ue1','-c','ue','--','ping','-I','uesimtun0',
                       '-c','40','-i','0.2','-s','800','-W','1',endpoint,ns='open5gs')
        (out/'stimulus.json').write_text(json.dumps(dict(start_ns=started,end_ns=time.time_ns(),
                                          endpoint=endpoint,log=ping),indent=2))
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
    if [v['seq'] for v in r] != list(range(210 if inline else 16)):
        raise RuntimeError('Incomplete probe')
    summary['samples'][t['pod']] = dict(count=len(r),seids=sorted({c[1] for v in r for c in v['counters']}),
                                       span_s=(r[-1]['start_ns']-r[0]['start_ns'])/1e9)
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
