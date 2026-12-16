# Concatenated after plan.py and executed on the UE network.
import socket,json,sys,time
ip,start,plan=json.loads(sys.argv[1])
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'uesimtun0\0')
s.connect((ip,9000))
assert s.getsockname()[0].startswith('10.41.')
payload=b'TS1'+bytes(997)
# A 50 ms left-endpoint grid, with fractional packets carried across all cells.
credit=0.
total=0
segid=0
counts=[0]*len(plan['segments'])
for g in range(round(plan['duration']/.05)):
    t=g*.05
    while segid+1<len(counts) and t>=plan['segments'][segid]['end']: segid+=1
    seg=plan['segments'][segid]
    r=rate(seg,t)
    before=credit
    credit+=r*.05
    n=int(credit)
    credit-=n
    for j in range(n):
        offset=((j+1-before)/r)
        target=start+round((t+offset)*1e9)
        time.sleep(max(0,(target-time.time_ns())/1e9))
        s.send(payload)
        total+=1
        counts[segid]+=1
print(json.dumps(dict(ue=s.getsockname(),start=start,finished=time.time_ns(),total=total,
                      segment_packets=counts,remaining_credit=credit)),flush=True)
