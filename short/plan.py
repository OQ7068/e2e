"""Frozen deterministic offered-load plans. Times are relative to source start."""
import math,random

def mixed(seed):
    rng=random.Random(seed)
    segments=[dict(kind='hold',start=0.,end=26.+rng.uniform(.1,1.2),a=145.,b=145.)]
    t=segments[-1]['end']
    windows=[]
    while True:
        ds=[rng.uniform(lo,hi) for lo,hi in [(5,9),(6,10),(1,2.5),(4,7),(6,10),(5,8)]]
        if t+sum(ds)>201: break
        near_end=98+8*math.sin(2*math.pi*ds[1]/3.7)+3*math.sin(2*math.pi*ds[1]/1.3)
        for kind,d,a,b in zip(['linear','near','short','linear','sustained','linear'],ds,
                              [145,98,near_end,98,135,98],[98,98,98,135,98,145]):
            end=t+d
            segments.append(dict(kind=kind,start=t,end=end,a=a,b=b))
            if kind in ('short','sustained'): windows.append([t-1,end-1,kind])
            t=end
    if t<201: segments.append(dict(kind='hold',start=t,end=201.,a=145.,b=145.))
    return dict(seed=seed,duration=201,segments=segments,windows=windows)

def rate(seg,t):
    u=max(0.,min(1.,(t-seg['start'])/(seg['end']-seg['start'])))
    a,b=seg['a'],seg['b']
    if seg['kind']=='near':
        v=t-seg['start']
        return 98+8*math.sin(2*math.pi*v/3.7)+3*math.sin(2*math.pi*v/1.3)
    if seg['kind']=='short':
        return a+(50-a)*2*u if u<=.5 else 50+(98-50)*(2*u-1)
    if seg['kind']=='sustained':
        if u<.2: return a+(62-a)*u/.2
        if u>.8: return 62+(b-62)*(u-.8)/.2
        return 62.
    return a+(b-a)*u
