import subprocess as sp,os,json,time,secrets,sys
NS='telsift-exp'
def k(*args,data=None):
    return sp.run([os.environ['KUBECTL'],'--context=minikube','-n',NS,*args],input=data,text=True,
                  stdout=sp.PIPE,check=True,timeout=80).stdout.strip()
def create(spec):
    return k('create','-f','-','-o','name',data=json.dumps(spec))
def resource(kind,name,**kwargs):
    return dict(apiVersion='v1',kind=kind,metadata=dict(name=name,namespace=NS),**kwargs)
def dbsecret(key):
    return dict(name=key,valueFrom=dict(secretKeyRef=dict(name='pilot-postgres',key='password')))
def db():
    return k('get','pod','pilot-pg','-o','jsonpath={.status.podIP}')
def sql(s):
    return k('exec','pilot-pg','--','psql','-XAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','pilot','-c',s)
def start_db():
    pvc='pilot-db-v1'
    if not k('get','secret','pilot-postgres','--ignore-not-found','-o','name'):
        create(resource('Secret','pilot-postgres',stringData={'password':secrets.token_urlsafe(32)}))
    if not k('get','pvc',pvc,'--ignore-not-found','-o','name'):
        create(resource('PersistentVolumeClaim',pvc,spec=dict(storageClassName='standard',
              accessModes=['ReadWriteOnce'],resources={'requests':{'storage':'2Gi'}})))
    k('wait','--for=jsonpath={.status.phase}=Bound','pvc/'+pvc,'--timeout=45s')
    pv=k('get','pvc',pvc,'-o','jsonpath={.spec.volumeName}')
    assert k('get','pv',pv,'-o','jsonpath={.spec.claimRef.namespace}/{.spec.claimRef.name}')==NS+'/'+pvc
    k('patch','pv',pv,'--type=merge','-p','{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}')
    c=dict(name='pg',image='postgres:16-alpine',imagePullPolicy='Never',
           env=[dbsecret('POSTGRES_PASSWORD'),dict(name='POSTGRES_DB',value='pilot'),
                dict(name='PGDATA',value='/var/lib/postgresql/data/pgdata')],
           volumeMounts=[dict(name='db',mountPath='/var/lib/postgresql/data')],
           resources=dict(requests=dict(memory='100Mi',cpu='50m'),limits=dict(memory='512Mi',cpu='1')),
           readinessProbe={'exec':{'command':['pg_isready','-h','127.0.0.1','-U','postgres','-d','pilot']},'periodSeconds':2})
    if not k('get','pod','pilot-pg','--ignore-not-found','-o','name'):
        create(resource('Pod','pilot-pg',spec=dict(automountServiceAccountToken=False,containers=[c],
               volumes=[dict(name='db',persistentVolumeClaim=dict(claimName=pvc))])))
    k('wait','--for=condition=Ready','pod/pilot-pg','--timeout=60s')
    print(pv,db(),sql('show server_version; show fsync; show synchronous_commit'))
    sql("""create table if not exists points (
      run text, method text, stream text, idx int, obs bigint not null, val double precision not null,
      received bigint not null, serial_id bigserial unique, primary key(run,method,stream,idx))""")
if __name__=='__main__':
    start_db()

def job(name,source,cfg,deadline,pg=False):
    env=[dict(name='CFG',value=json.dumps(cfg))]
    if pg:
        env += [dbsecret('PGPASSWORD'),dict(name='PGHOST',value=db())]
    c=dict(name='worker',image='telsift-dbclient:pilot' if pg else 'python:3.10-slim',
           imagePullPolicy='Never',command=['python3','-Bu','-c',source],env=env,
           securityContext=dict(runAsNonRoot=True,runAsUser=65534,allowPrivilegeEscalation=False,
                                readOnlyRootFilesystem=True,capabilities=dict(drop=['ALL'])),
           resources=dict(limits=dict(cpu='1',memory='160Mi')))
    pod=dict(restartPolicy='Never',automountServiceAccountToken=False,enableServiceLinks=False,
             securityContext=dict(seccompProfile=dict(type='RuntimeDefault')),containers=[c])
    create(dict(apiVersion='batch/v1',kind='Job',metadata=dict(name=name,namespace=NS),
                spec=dict(activeDeadlineSeconds=deadline,ttlSecondsAfterFinished=300,backoffLimit=0,template=dict(spec=pod))))
def podinfo(name):
    pods=json.loads(k('get','pods','-l','job-name='+name,'-o','json'))['items']
    return pods[0]['status'] if pods else {}
def ready(name):
    for _ in range(40):
        s=podinfo(name)
        if s.get('phase')=='Running' and 'READY' in k('logs','job/'+name): return s['podIP']
        if s.get('phase')=='Failed': break
        time.sleep(.4)
    raise RuntimeError(name,k('logs','job/'+name))
