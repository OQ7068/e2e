class Fixed:
    __slots__=('gap','start')
    def __init__(self,gap): self.gap,self.start=gap,None
    def observe(self,p):
        if self.start is None: self.start=p.index
        return (p,) if (p.index-self.start)%self.gap==0 else ()

class Change:
    __slots__=('h','last','bad')
    def __init__(self,h): self.h,self.last,self.bad=h,None,None
    def observe(self,p):
        bad=p.value<=800000
        q=self.last
        if bad!=self.bad or p.index-q.index>=30 or abs(p.value-q.value)>=self.h*max(abs(q.value),1e-6):
            self.last,self.bad=p,bad
            return (p,)
        return ()

class DMP:
    __slots__=('h','gap','last')
    def __init__(self,h): self.h,self.gap,self.last=h,5,None
    def observe(self,p):
        q=self.last
        if q is not None:
            if p.index-q.index<self.gap: return ()
            high=abs(p.value-q.value)/max(abs(q.value),1e-6)>=self.h
            self.gap=max(1,self.gap-1) if high else min(120,self.gap+1)
        self.last=p
        return (p,)

class Adap:
    __slots__=('end','cap','due','slope')
    def __init__(self,end,cap):
        self.end,self.cap,self.due,self.slope=end,cap,0,(1-end)/.8
    def observe(self,p):
        if p.index<self.due: return ()
        self.due=p.index+round(max(1,self.end+self.slope*min(.8,abs(p.value)/self.cap)))
        return (p,)

class SDT:
    __slots__=('tol','anchor','prev','lo','hi')
    def __init__(self,tol): self.tol,self.anchor=tol,None
    def observe(self,p):
        if self.anchor is None:
            self.prev=self.anchor=p
            self.lo,self.hi=-float('inf'),float('inf')
            return (p,)
        d=p.value-self.anchor.value
        n=p.index-self.anchor.index
        self.lo=max(self.lo,(d-self.tol)/n)
        self.hi=min(self.hi,(d+self.tol)/n)
        out=()
        if self.lo>self.hi:
            self.anchor=self.prev
            out=(self.prev,)
            d=p.value-self.prev.value
            self.lo,self.hi=d-self.tol,d+self.tol
        self.prev=p
        return out

class Perf:
    __slots__=('sigma','hist','last','gap','prev')
    def __init__(self,sigma): self.sigma,self.hist,self.last,self.gap=sigma,[],None,1
    def observe(self,p):
        h=self.hist
        enough=len(h)>=3
        if enough:
            pred=h[-1]+(h[-1]-h[0])/(len(h)-1)
            fail=not (1-self.sigma<pred/p.value<1+self.sigma) if abs(p.value)>1e-12 else abs(pred)>1e-12
            if fail:
                out=(p,) if self.last==p.index-1 else (self.prev,p)
                self.hist,self.last,self.gap,self.prev=[p.value],p.index,1,p
                return out
        h.append(p.value)
        if len(h)>20: h.pop(0)
        self.prev=p
        if self.last is None or p.index-self.last>=self.gap:
            self.last=p.index
            if enough: self.gap=min(90,self.gap+1)
            return (p,)
        return ()

extra=dict(fixed=Fixed,sdt=SDT,adap=Adap,dmp=DMP,perf=Perf,chg=Change)
