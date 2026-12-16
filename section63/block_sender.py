import os,json,time,base64,http.client,resource
cfg=json.loads(os.environ['CFG']);clock=time.time_ns
def report(**x):print(json.dumps(x),flush=True)
def tx():
    with open('/sys/class/net/eth0/statistics/tx_bytes') as f:return int(f.read())
def wait(t):time.sleep(max(0,(t-clock())/1e9))
conn=http.client.HTTPConnection(cfg['ip'],8080,timeout=3)
print('READY',flush=True)
wait(cfg['start']-50000000)
report(begin=clock(),tx=tx(),cpu=time.process_time_ns())
for seq,offset,body in cfg['messages']:
    if seq==163:
        wait(cfg['start']+cfg['cut_offset']-30000000)
        report(steady=clock(),tx=tx(),cpu=time.process_time_ns())
    wait(cfg['start']+offset)
    payload=base64.b64decode(body)
    released=clock()
    conn.request('POST','/'+cfg['token'],payload,{'X-Sequence':str(seq)})
    res=conn.getresponse();raw=res.read()
    assert res.status==200
    rx,ack=json.loads(raw)
    report(seq=seq,released=released,size=len(payload),rx=rx,ack=ack)
conn.close()
report(done=clock(),tx=tx(),cpu=time.process_time_ns(),rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
