"""Constant packet size, vary packet spacing continuously on UE1 without restarting flows."""
import socket,json,sys,time
ip,start,phases=json.loads(sys.argv[1])
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'uesimtun0\0')
s.connect((ip,9000))
assert s.getsockname()[0].startswith('10.41.')
payload=b'TS1'+bytes(997)
n=0
for duration,pps in phases:
    target=start
    stop=start+duration*10**9
    initial=n
    step=round(1e9/pps)
    while target<stop:
        time.sleep(max(0,(target-time.time_ns())/1e9))
        s.send(payload)
        n+=1
        target+=step
    print(json.dumps(dict(ue=s.getsockname(),start=start,end=stop,pps=pps,packets=n-initial,total=n)),flush=True)
    start=stop
