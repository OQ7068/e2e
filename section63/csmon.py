"""Pre-encode real CSMON blocks and independently decode their wire representation."""
import ast,sys,struct,base64
from struct import Struct
from pathlib import Path
from common import R,points,read
sys.path.insert(0,str(R.parent/'comnet/reference'))
import numpy as np
import pandas as pd
from baselines import KalmanSparsityFilter,HardThresholdingPursuit
def definitions(file,names):
    p=R.parent/'comnet/revision_episode'/file
    tree=ast.parse(p.read_text())
    tree.body=[n for n in tree.body if getattr(n,'name','') in names or
               isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names]
    exec(compile(tree,str(p),'exec'),globals())
definitions('reviewer_csmon.py',{'SIZE','BLOCK','haar','BASIS','encode'})
RAW=struct.Struct('<QQd')
META=struct.Struct('<dI')
def encode_wire(pts,factor=10,seed=42,scale_override=None,include_raw=True):
    vals=np.array([p[2] for p in pts[100:]])
    scale=scale_override if scale_override is not None else max(float(np.quantile(abs(np.array([p[2] for p in pts[:100]])),.99)),1e-12)
    rng=np.random.default_rng(seed);tracker=KalmanSparsityFilter(init_s=3);solver=HardThresholdingPursuit()
    side_projection=rng.choice([-1.,1.],size=(8,SIZE))/np.sqrt(8)
    messages=[(p[0],b'R'+RAW.pack(*p)) for p in pts[:100]] if include_raw else []
    for block,start in enumerate(range(0,len(vals),SIZE)):
        raw=vals[start:start+SIZE]/scale
        padded=np.pad(raw,(0,SIZE-len(raw)),mode='edge')
        sparse=min(SIZE,tracker.predict())
        measurements=min(SIZE,max(2,int(np.ceil(factor*sparse))))
        projection=rng.normal(0.,1/np.sqrt(measurements),size=(measurements,SIZE))
        observed=projection@padded
        side=side_projection@padded if (block+1)%4==0 else np.array([])
        end=start+len(raw)-1
        packet=BLOCK.pack(start,end,len(raw),measurements,len(side),sparse)+np.r_[observed,side].astype('<f8').tobytes()
        wire=np.frombuffer(packet,dtype='<f8',offset=BLOCK.size)
        coeffs=solver.solve(wire[:measurements],projection@BASIS,min(sparse,measurements))
        current=BASIS@coeffs
        if len(side):
            residual=np.linalg.norm(wire[measurements:]-side_projection@current)
            active=np.count_nonzero(abs(coeffs)>.08*max(abs(coeffs)))
            tracker.update(max(1,int(active+round(1.5*residual))))
        times=[p[1] for p in pts[100+start:101+end]]
        msg=b'B'+META.pack(scale,seed)+struct.pack('<'+'Q'*len(times),*times)+packet
        messages.append((100+end,msg))
    return messages,scale
def decode_wire(messages):
    blocks=[b for b in messages if b[:1]==b'B']
    if not blocks:return []
    scale,seed=META.unpack_from(blocks[0],1)
    rng=np.random.default_rng(seed);tracker=KalmanSparsityFilter(init_s=3);solver=HardThresholdingPursuit()
    side_projection=rng.choice([-1.,1.],size=(8,SIZE))/np.sqrt(8)
    decoded=[]
    for msg in blocks:
        sc,se=META.unpack_from(msg,1);assert (sc,se)==(scale,seed)
        pos=1+META.size
        # Header length is fixed. The timestamp list precedes the original packet.
        candidates=[]
        for length in range(1,SIZE+1):
            off=pos+8*length
            if off+BLOCK.size>len(msg):break
            start,end,n,measurements,side,sparse=BLOCK.unpack_from(msg,off)
            if n==length and end-start+1==n and 0<measurements<=SIZE and off+BLOCK.size+8*(measurements+side)==len(msg):
                candidates.append((off,start,end,n,measurements,side,sparse))
        assert len(candidates)==1
        off,start,end,n,measurements,side,sparse=candidates[0]
        times=struct.unpack_from('<'+'Q'*n,msg,pos)
        assert sparse==min(SIZE,tracker.predict())
        projection=rng.normal(0.,1/np.sqrt(measurements),size=(measurements,SIZE))
        wire=np.frombuffer(msg,dtype='<f8',offset=off+BLOCK.size)
        coeffs=solver.solve(wire[:measurements],projection@BASIS,min(sparse,measurements))
        current=BASIS@coeffs
        if side:
            residual=np.linalg.norm(wire[measurements:]-side_projection@current)
            active=np.count_nonzero(abs(coeffs)>.08*max(abs(coeffs)))
            tracker.update(max(1,int(active+round(1.5*residual))))
        decoded.extend((100+start+i,t,float(v*scale)) for i,(t,v) in enumerate(zip(times,current[:n])))
    return decoded
def prepare():
    pts=points()
    messages,scale=encode_wire(pts)
    decoded=decode_wire([m for i,m in messages])
    ref,_,counts=encode(np.array([p[2] for p in pts[100:]]),10,scale,42)
    np.testing.assert_allclose([p[2] for p in decoded],ref,rtol=1e-12,atol=1e-8)
    assert [p[:2] for p in decoded]==[(p[0],p[1]) for p in pts[100:]]
    assert int(counts[:,1].sum())==3464 and len(counts)==11
    return messages,scale,int(counts[:,1].sum())
