"""Small controlled UDP direction test via UE1 with no change to UE files/routes."""
import subprocess as sp, time,json,os,urllib.request as url,re
from pathlib import Path
def run(*args):
    return sp.check_output(args,text=True,timeout=25)
def k(*args):
    return run(os.environ['KUBECTL'],'--context=minikube','-n','open5gs',*args)
def discover():
    pods=json.loads(k('get','pods','-o','json'))['items']
    def info(prefix):
        p,=[p for p in pods if p['metadata']['name'].startswith(prefix+'-')]
        assert all(c['ready'] for c in p['status']['containerStatuses'])
        return dict(pod=p['metadata']['name'],uid=p['metadata']['uid'],ip=p['status']['podIP'],
                    containers={c['name']:c['containerID'].split('://')[1] for c in p['status']['containerStatuses']})
    return {key:info(key) for key in ('ueransim-ue1','open5gs-upf1','open5gs-upf2','iperf3-server')}
def client(p):
    return ['docker','run','--rm','--pull=never','--cap-drop','ALL','--read-only','--tmpfs','/tmp:size=4m',
            '--network','container:'+p['ueransim-ue1']['containers']['ue']]
opener=url.build_opener(url.ProxyHandler({}))
def counters(ip):
    with opener.open('http://'+ip+':9090/metrics',timeout=2) as res:
        raw=res.read().decode()
    return {s+'-'+d:int(n) for d,s,n in re.findall(r'fivegs_ep_n3_gtp_(in|out)datavolumen3upf_seid\{seid="(\d+)"\} (\d+)',raw)}
if __name__=='__main__':
    p=discover()
    out=Path('results')/time.strftime('direction-%Y%m%d-%H%M%S')
    out.mkdir()
    print(out,flush=True)
    (out/'identity.json').write_text(json.dumps(p,indent=2))
    dest=p['iperf3-server']['ip']
    route=k('exec',p['ueransim-ue1']['pod'],'-c','ue','--','ip','route','get',dest,'oif','uesimtun0')
    (out/'route.txt').write_text(route)
    for label,extra in [('idle',None),('up',[]),('down',['-R']),('recovery',None)]:
        def sample():
            return {key:counters(p[key]['ip']) for key in p if 'upf' in key}
        before=sample()
        t=time.time_ns()
        if extra is not None:
            cmd=client(p)+['networkstatic/iperf3:latest','-c',dest,'--bind-dev','uesimtun0','-u','-l','1000','-b','1M','-t','5','-J','--get-server-output','--connect-timeout','3000']+extra
            log=run(*cmd)
            (out/(label+'.json')).write_text(log)
            j=json.loads(log)
            assert not j.get('error') and '10.41.' in j['start']['connected'][0]['local_host']
            print(j['end']['sum'],flush=True)
        else: time.sleep(3)
        after=sample()
        changes={k:{s:after[k][s]-n for s,n in before[k].items()} for k in before}
        print(label,changes,flush=True)
        (out/(label+'-delta.json')).write_text(json.dumps(dict(before=before,after=after,delta=changes,start=t,end=time.time_ns()),indent=2))
    assert p==discover()
