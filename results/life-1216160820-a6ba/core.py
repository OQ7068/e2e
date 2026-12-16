"""Injected after retention.py in the worker. Only successful snapshots call sync."""
import json
import math
import time
import os

def metric(i,uid):
    # Nominal / short trough / recovery / open tail around 40s.
    phase=i%40
    value={20:740000,21:350000,22:670000,23:760000,37:690000,38:390000,39:540000}.get(phase,1100000)
    return value+int(uid[:4],16)%10000+3000*(i%5)

def key(uid,label='uplink_bps'):
    return 'telsift-exp/'+uid+'/'+label

class Registry:
    def __init__(self,policy,emit):
        self.policy,self.emit=policy,emit
        self.states={}
        self.live={}
        self.last=-1

    def sync(self,seq,targets):
        if seq!=self.last+1:raise ValueError('snapshot sequence')
        live={key(o['uid']):o for o in targets}
        if len(live)!=len(targets):raise ValueError('duplicate UID')
        self.last=seq
        self.live=live
        for k,s in list(self.states.items()):
            if k in live:
                s['miss']=0
            else:
                s['miss']+=1
                if s['miss']>=3:
                    obj=s['obj']
                    self.emit('retire',stream=k,n=s['n'],seq=seq,open=bool(obj.b_i),
                              pending=bool(obj.phi and not obj.sent))
                    del self.states[k]
        for k,o in live.items():
            if k not in self.states:
                self.states[k]=dict(n=0,miss=0,obj=TelSift(self.policy))
                self.emit('join',stream=k,name=o['name'],seq=seq)

    def observe(self,k,uid,i,x,ts):
        if k not in self.live or key(uid)!=k:raise ValueError('UID mismatch')
        s=self.states[k]
        if i!=s['n'] or not math.isfinite(x):raise ValueError('index/value')
        s['n']+=1
        return s['obj'].observe(Point(i,ts,x))
