import socket,json,os,time
cfg=json.loads(os.environ['CFG'])
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.bind(('',9000))
s.settimeout(.25)
n=0
bins={}
addresses={}
print('READY',flush=True)
while time.time_ns()<cfg['until']:
    try: data,addr=s.recvfrom(2048)
    except socket.timeout: continue
    if data.startswith(b'TS1'):
        now=time.time_ns()
        sec=(now-cfg['source_start'])//1000000000
        bins[sec]=bins.get(sec,0)+1
        key=addr[0]
        addresses[key]=addresses.get(key,0)+1
        n+=1
print(json.dumps(dict(per_second=bins,source_addresses=addresses)),flush=True)
print('TOTAL',n,n*1000,flush=True)
