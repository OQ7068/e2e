from cluster import k,job,podinfo
import time,json
from pathlib import Path
source="""import socket,json,urllib.request as u
op=u.build_opener(u.ProxyHandler({}))
for ip in json.loads(__import__("os").environ["CFG"])["ips"]:
    with op.open("http://"+ip+":9090/metrics",timeout=2) as r: print(json.dumps(dict(direct=ip,status=r.status)))
for nf in ('upf','smf','amf'):
    name=nf+'-metrics-service.open5gs.svc'
    for addr in [name,name+'.cluster.local.']:
        try:
            ips=sorted(set(i[4][0] for i in socket.getaddrinfo(addr,9090,socket.AF_INET)))
            ok={}
            for ip in ips:
                if ip in json.loads(__import__('os').environ['CFG'])['ips']:
                    with op.open('http://'+ip+':9090/metrics',timeout=1) as r:
                        ok[ip]=r.status
            print(json.dumps(dict(name=addr,ips=ips,ok=ok)))
        except Exception as e: print(json.dumps(dict(name=addr,error=str(e))))
"""
import subprocess,os
ep=json.loads(subprocess.check_output([os.environ['KUBECTL'],'--context=minikube','-n','open5gs','get','endpoints','upf-metrics-service','smf-metrics-service','amf-metrics-service','-o','json']))
ips=[a['ip'] for obj in ep['items'] for s in obj['subsets'] for a in s['addresses']]
ips.extend(subprocess.check_output([os.environ['KUBECTL'],'--context=minikube','-n','open5gs','get','svc','amf-metrics-service','-o','jsonpath={.spec.clusterIP}'],text=True).split())
name='dns-pilot-'+str(int(time.time()))
job(name,source,dict(ips=ips),40)
k('wait','--for=condition=complete','job/'+name,'--timeout=50s')
logs=k('logs','job/'+name)
print(logs)
Path('results/pilot-dns.jsonl').write_text(logs+'\n')
