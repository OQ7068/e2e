import socket,json,os,time
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.bind(('',9000))
s.settimeout(.25)
n=0
total=0
print('READY')
while time.time_ns()<json.loads(os.environ['CFG'])['until']:
    try: data,addr=s.recvfrom(2048)
    except socket.timeout: continue
    if data.startswith(b'TS1'):
        total+=len(data)
        n+=1
        if n%500==0:print(time.time_ns(),addr,n,total)
print('TOTAL',n,total)
