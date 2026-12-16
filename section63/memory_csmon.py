"""Independent-process incremental RSS for real CSMON stream states."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,copy,gc,resource,subprocess,json
from pathlib import Path
from common import points,table,save
from csmon import np,KalmanSparsityFilter,HardThresholdingPursuit,BASIS,SIZE
def rss():return int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024
def checkpoints(pts):
    scale=max(float(np.quantile(abs(np.array([p[2] for p in pts[:100]])),.99)),1e-12)
    rng=np.random.default_rng(42);side=rng.choice([-1.,1.],size=(8,SIZE))/np.sqrt(8)
    tracker=KalmanSparsityFilter(init_s=3);solver=HardThresholdingPursuit()
    cp=[]
    vals=np.array([p[2] for p in pts[100:]])/scale
    for b in range(11):
        cp.append((copy.deepcopy(rng.bit_generator.state),copy.deepcopy(tracker)))
        if b==10:break
        raw=vals[b*SIZE:(b+1)*SIZE];assert len(raw)==SIZE
        sparse=min(SIZE,tracker.predict());m=min(SIZE,max(2,int(np.ceil(10*sparse))))
        proj=rng.normal(0.,1/np.sqrt(m),size=(m,SIZE));obs=proj@raw
        z=side@raw if (b+1)%4==0 else np.array([])
        coeff=solver.solve(obs,proj@BASIS,min(sparse,m));cur=BASIS@coeff
        if len(z):
            residual=np.linalg.norm(z-side@cur)
            active=np.count_nonzero(abs(coeff)>.08*max(abs(coeff)))
            tracker.update(max(1,int(active+round(1.5*residual))))
    return cp
class State:
    __slots__=('rng','tracker','values','timestamps','fill','blocks')
    def __init__(self,stop,cp,pts):
        n=stop-100;blocks=min(10,n//SIZE);fill=n-blocks*SIZE
        rs,tr=cp[blocks]
        self.rng=np.random.default_rng(0);self.rng.bit_generator.state=copy.deepcopy(rs)
        self.tracker=copy.deepcopy(tr)
        self.values=np.zeros(SIZE,dtype=np.float64)
        self.timestamps=np.zeros(SIZE,dtype=np.uint64)
        self.values[:fill]=[p[2] for p in pts[100+blocks*SIZE:stop]]
        self.timestamps[:fill]=[p[1] for p in pts[100+blocks*SIZE:stop]]
        self.fill,self.blocks=fill,blocks
def measure(n,rep):
    pts=points();cp=checkpoints(pts)
    # Shared immutable basis and projection are not replicated per stream.
    gc.collect();base=rss();peak0=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    states=[State(200+j%601,cp,pts) for j in range(n)]
    gc.collect();after=rss();peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert len(states)==n
    print(json.dumps(dict(rep=rep,n=n,base_kib=base,after_kib=after,delta_kib=after-base,
                          peak_before_kib=peak0,peak_after_kib=peak)))
def main(out):
    rows=[]
    for rep in range(3):
        for n in (100,500,1000,2000,5000):
            raw=subprocess.check_output([sys.executable,'-B',__file__,str(n),str(rep)],text=True)
            rows.append(json.loads(raw))
    table(Path(out)/'csmon-memory-runs.csv',rows)
if __name__=='__main__':
    if len(sys.argv)==3:measure(int(sys.argv[1]),int(sys.argv[2]))
    else:main(sys.argv[1])
