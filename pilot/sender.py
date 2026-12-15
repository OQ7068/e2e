# Executed after retention.py in the same Python process
import time,queue,threading,resource,os,json,http.client,urllib.request,re
cfg=json.loads(os.environ['CFG'])
clock=time.time_ns
start=cfg['start']
def report(**kw):
    with lock:
        print(json.dumps(kw),flush=True)
lock=threading.Lock()
def tx():
    with open('/sys/class/net/eth0/statistics/tx_bytes') as f:
        return int(f.read())
def wait_until(ns):
    time.sleep(max(0,(ns-clock())/1e9))
def worker(method,q):
    conn=http.client.HTTPConnection(cfg['ips'][method],8080,timeout=2)
    while True:
        msg=q.get()
        if msg is None:
            conn.close()
            return
        idx,dec,records=msg
        body=json.dumps([cfg['run'],method.ljust(5),cfg['stream'],records],separators=(',',':')).encode()
        for attempt in range(2):
            sent=clock()
            try:
                conn.request('POST','/'+cfg['token'],body)
                response=conn.getresponse()
                raw=response.read()
                if response.status!=200:
                    report(rejected=response.status,method=method,idx=idx)
                    break
                rx,ack,new=json.loads(raw)
                report(method=method,idx=idx,ids=[p.index for p in records],dec=dec,sent=sent,rx=rx,
                       ack=ack,reply=clock(),new=new,size=len(body),attempt=attempt)
                break
            except (OSError,http.client.HTTPException) as e:
                report(method=method,idx=idx,error=str(e),attempt=attempt)
                conn.close()
        q.task_done()
policies={'full':Full,'guard':lambda:Guarded(cfg['policy'],cfg['period']),'tel':lambda:TelSift(cfg['policy'])}
qs={}
threads=[]
active={}
for name in cfg['ips']:
    active[name]=policies[name]()
    qs[name]=queue.Queue(64)
    t=threading.Thread(target=worker,args=(name,qs[name]))
    t.start()
    threads.append(t)
def submit(m,i,d,events):
    try: qs[m].put_nowait((i,d,events))
    except queue.Full: report(drop=True,method=m,idx=i)
def observe(p):
    released=clock()
    for m,policy in active.items():
        events=policy.observe(p)
        d=clock()
        if events: submit(m,p.index,d,events)
    report(point=p,released=released,observed=clock())
def execute():
    print('READY',flush=True)
    if cfg['mode']=='check':
        wait_until(start)
        pts=[Point(i,start+i*1000000,float(i)) for i in range(6)]
        for batch in [(pts[0],),(pts[3],),(pts[1],pts[4]),(pts[1],pts[4]),(pts[2],pts[1]._replace(value=-1.))]:
            time.sleep(.1)
            submit('tel',batch[-1].index,clock(),batch)
        return
    wait_until(start-50000000)
    report(begin=clock(),tx=tx(),cpu=time.process_time_ns())
    if cfg['mode']=='live':
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        pattern=re.compile(r'^fivegs_ep_n3_gtp_indatavolumen3upf_seid\{seid="'+cfg['seid']+r'"\} (\d+)$',re.M)
        prior=None
        for i in range(cfg['n']+1):
            wait_until(start+i*cfg['step'])
            before=clock()
            with opener.open('http://'+cfg['upf']+':9090/metrics',timeout=1) as res:
                data=res.read().decode()
            now=clock()
            at=(before+now)//2
            counter=int(pattern.search(data)[1])
            report(counter=counter,before=before,after=now,seq=i)
            if prior is not None:
                dt=at-prior
                if not .7*cfg['step'] < dt < 1.3*cfg['step'] or counter<prev:
                    raise RuntimeError('interval or counter reset')
                observe(Point(i-1,at,(counter-prev)*8e9/dt))
            prior,prev=at,counter
    else:
        for i,(offset,v) in enumerate(cfg['trace']):
            if cfg['mode']=='replay' and i==cfg['policy']['warmup_points']:
                wait_until(start+offset-30000000)
                if any(q.unfinished_tasks for q in qs.values()):
                    raise RuntimeError('warmup still in flight at measurement boundary')
                report(steady=clock(),tx=tx(),cpu=time.process_time_ns())
            wait_until(start+offset)
            observe(Point(i,clock(),v))
try: execute()
finally:
    for q in qs.values(): q.put(None)
    for t in threads: t.join()
    time.sleep(.1)
    report(done=clock(),tx=tx(),cpu=time.process_time_ns(),rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
