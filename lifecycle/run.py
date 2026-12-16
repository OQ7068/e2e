"""Default is local loopback integration. --run creates only run-scoped test Pods."""
import sys,os,json,time,secrets,subprocess as sp,hashlib,socket,tempfile,shutil,contextlib,threading
from pathlib import Path
from http.client import HTTPConnection
D=Path(__file__).resolve().parent
R=D.parent
os.chdir(R)
sys.path.insert(0,str(R/'short'))
from cluster import resource,create,k
os.environ.setdefault('KUBECTL',str(Path.home()/'.minikube/cache/linux/amd64/v1.32.0/kubectl'))
assert __debug__ and sys.argv[1:] in ([],['--run'])
real=bool(sys.argv[1:])
run='life-'+time.strftime('%m%d%H%M%S')+'-'+secrets.token_hex(2)
out=R/'results'/run if real else Path(tempfile.mkdtemp(prefix='life-local-'))
out.mkdir(exist_ok=not real)
print(out,flush=True)
token=secrets.token_hex(16)
policy=json.loads(Path('short/candidate.json').read_text())['policy']
source='\n'.join(Path(p).read_text() for p in ['retention.py','lifecycle/core.py','lifecycle/worker.py'])
compile(source,'worker','exec')
deadline=time.time_ns()+int(540e9)
cfg=dict(policy=policy,step=.25 if real else .02,token=token,until=deadline)
def save(file,x):(out/file).write_text(json.dumps(x,indent=2))
save('plan.json',dict(run=run,mode='kubernetes' if real else 'local',step=cfg['step'],policy=policy,
                      stages=[2,4,8,4,2,2],duration=40 if real else 3.1,misses=3,
                      source_sha=hashlib.sha256(source.encode()).hexdigest()))
(out/'worker-source.py').write_text(source)
for p in ['run.py','audit.py','core.py','worker.py','LUNA.md']:
    if (D/p).exists():shutil.copy(D/p,out/p)
shutil.copy('retention.py',out/'retention.py')
def trace(kind,**kw):
    with (out/'host.jsonl').open('a') as f:print(json.dumps(dict(kind=kind,t=time.time_ns(),**kw)),file=f)
def freeport():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
names={}
workers={}
forward=None
def spawn(label,role,**extra):
    name=run+'-'+label
    port=8080 if real else freeport()
    c=dict(cfg,role=role,port=port,**extra)
    if real:
        env=[dict(name='CFG',value=json.dumps(c)),dict(name='POD_UID',valueFrom={'fieldRef':{'fieldPath':'metadata.uid'}})]
        container=dict(name='worker',image='python:3.10-slim',imagePullPolicy='Never',
            command=['python3','-Bu','-c',source],env=env,ports=[dict(containerPort=8080)],
            resources={'requests':{'cpu':'10m','memory':'24Mi'},'limits':{'cpu':'1','memory':'128Mi'}},
            securityContext=dict(runAsUser=65534,runAsNonRoot=True,allowPrivilegeEscalation=False,
                                 readOnlyRootFilesystem=True,capabilities={'drop':['ALL']}))
        container['readinessProbe']=dict(tcpSocket=dict(port=8080),periodSeconds=1,failureThreshold=2)
        pod=resource('Pod',name,spec=dict(containers=[container],restartPolicy='Never',activeDeadlineSeconds=560,
                     terminationGracePeriodSeconds=1,automountServiceAccountToken=False,
                     enableServiceLinks=False,securityContext={'seccompProfile':{'type':'RuntimeDefault'}}))
        pod['metadata']['labels']={'life-run':run,'life-role':role,'life-slot':label}
        create(pod)
        names[label]=name
    else:
        uid=secrets.token_hex(16)
        c.update(bind='127.0.0.1',timeout=1,txfile='/sys/class/net/lo/statistics/tx_bytes')
        with (out/(label+'.log')).open('w') as f:
            p=sp.Popen([sys.executable,'-Bu','-c',source],env=dict(os.environ,CFG=json.dumps(c),POD_UID=uid),stdout=f,stderr=f)
        workers[label]=p
        names[label]=dict(uid=uid,name=name,addr='127.0.0.1:'+str(port),role=role)
    trace('create',name=name,role=role)

def ready():
    if not real:
        return [o for label,o in list(names.items()) if workers.get(label) is not None and
                'READY' in (out/(label+'.log')).read_text()[:10]]
    pods=json.loads(k('get','pods','-l','life-run='+run,'-o','json'))['items']
    result=[]
    for p in pods:
        m=p['metadata'];s=p['status']
        if m.get('deletionTimestamp'):continue
        if s['phase']=='Failed':raise RuntimeError(m['name']+' failed')
        if any(c['type']=='Ready' and c['status']=='True' for c in s.get('conditions',[])):
            result.append(dict(uid=m['uid'],name=m['name'],addr=s['podIP']+':8080',role=m['labels']['life-role']))
    return sorted(result,key=lambda o:o['name'])

def remove(label):
    if real:
        name=names[label]
        trace('delete_request',name=name)
        k('delete','pod','-l','life-run='+run+',life-slot='+label,'--wait=true','--timeout=15s')
    else:
        trace('delete_request',name=names[label]['name'])
        workers[label].terminate()
        workers.pop(label).wait(3)
    del names[label]

def wait_role(role):
    for _ in range(50):
        for o in ready():
            if o['role']==role:return o['addr']
        time.sleep(.4 if real else .02)
    raise RuntimeError('startup timeout '+role)

def push(data):
    con=HTTPConnection(addr,timeout=4)
    try:
        con.request('POST','/'+token,json.dumps(data).encode())
        if con.getresponse().read()!=b'true':raise RuntimeError('snapshot rejected')
    finally:con.close()

def check_forward():
    for _ in range(50):
        try:
            with socket.create_connection(('127.0.0.1',port),.3):return
        except OSError:time.sleep(.1)
    raise RuntimeError('port-forward unavailable')

def drive():
    global addr,forward,port
    spawn('rx','receiver')
    spawn('tx','collector',receiver=wait_role('receiver'))
    addr=wait_role('collector')
    if real:
        port=freeport()
        with (out/'forward.log').open('w') as f:
            forward=sp.Popen([os.environ['KUBECTL'],'--context=minikube','-n','telsift-exp','port-forward',
                '--address=127.0.0.1','pod/'+names['tx'],str(port)+':8080'],stdout=f,stderr=f)
        addr='127.0.0.1:'+str(port)
        check_forward()
    seq=0
    prev=0
    for phase,n in enumerate([2,4,8,4,2,2,0]):
        change_errors=[]
        def changes():
            try:
                if phase==5:
                    remove('p1')
                    spawn('p1','source')
                for j in range(prev,n):spawn('p'+str(j),'source')
                for j in reversed(range(n,prev)):remove('p'+str(j))
            except Exception as exc:change_errors.append(exc)
        thread=threading.Thread(target=changes)
        thread.start()
        start=None
        started=time.monotonic()
        stable=0
        while True:
            before=time.monotonic()
            if before-started>85:raise RuntimeError('phase timeout')
            if change_errors:raise change_errors[0]
            try:targets=[o for o in ready() if o['role']=='source']
            except sp.CalledProcessError:
                trace('discovery_error',phase=phase)
                time.sleep(1)
                continue
            data=dict(phase=phase,seq=seq,targets=targets)
            trace('list',**data)
            push(data)
            seq+=1
            if not thread.is_alive() and not change_errors and len(targets)==n and {o['name'] for o in targets}=={run+'-p'+str(j) for j in range(n)}:
                if start is None:
                    start=before
                    trace('stable',phase=phase,seq=seq-1)
                    print(phase,n,'Ready',flush=True)
                stable+=1
                if (n and before-start>=(40 if real else 3.1)) or (not n and stable>=4):break
            else:
                start=None
                stable=0
            time.sleep(max(0,(1 if real else .12)-(time.monotonic()-before)))
        thread.join()
        prev=n
    time.sleep(.5 if real else .05)
    push('stop')
    for label in ['tx','rx']:
        if real:
            k('wait','--for=jsonpath={.status.phase}=Succeeded','pod/'+names[label],'--timeout=20s')
        else:assert workers[label].wait(8)==0
try:
    if real:
        sp.run(['sha256sum','--quiet','-c','lifecycle/frozen.sha256'],check=True)
        assert not json.loads(k('get','pods','-l','life-run','-o','json'))['items'],'existing lifecycle pods'
    drive()
finally:
    if forward:
        forward.terminate()
        forward.wait(5)
    if real:
        for label in ['tx','rx']:
            if label in names:
                with contextlib.suppress(Exception):(out/(label+'.log')).write_text(k('logs',names[label]))
        if names:k('delete','pod','-l','life-run='+run,'--wait=true','--timeout=30s')
    else:
        for p in workers.values():
            if p.poll() is None:p.terminate()
            p.wait(3)
sp.run([sys.executable,'-B',str(D/'audit.py'),str(out)],check=True)
