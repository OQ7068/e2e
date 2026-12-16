"""In-process, single-writer policies. One instance per uninterrupted metric stream.
Input index is the count of valid observations. Discard the instance on cutoff.
No queue, trace buffer, clock, or network client is owned by a policy.
"""
import math
from typing import NamedTuple


class Point(NamedTuple):
    index: int
    timestamp_ns: int
    value: float


class Full:
    __slots__ = ()

    def observe(self, p):
        return (p,)


class Guarded:
    __slots__ = ('limit', 'lower', 'period', 'last', 'violating')

    def __init__(self, cfg, period):
        self.limit = cfg['sla_limit']
        self.lower = cfg['sla_direction'] == 'lower'
        self.period = max(1, int(period))
        self.last = self.violating = None

    def observe(self, p):
        bad = p.value <= self.limit if self.lower else p.value >= self.limit
        keep = bad != self.violating or p.index - self.last >= self.period
        self.violating = bad
        if keep:
            self.last = p.index
            return (p,)
        return ()


class TelSift:
    """Scalar port of frozen/reference/pearl.py. Commit is the last step's
    (candidate index, closure index, already exported) or None.
    """
    __slots__ = (
        # --- config-derived read-only scalars ---
        "cfg", "w",
        "alpha", "beta", "epsilon",
        "kappa", "lambda_max", "lambda_min", "lambda_i",
        "sla_limit", "sla_direction", "gamma", "zeta",
        "enable_sla_risk", "enable_boundary_guards",
        "enable_transition_marker", "protect_baseline",
        "commit", "sent",
        "I_min", "H_max", "H_i", "H_act",
        "rho_active", "rho_stable",
        "deadband", "delta_calm", "L_calm", "d0",
        "warmup_points",
        # --- 13 persistent per-stream controller variables ---
        "n_i", "x_prev", "x_last", "t_last_s",
        "mu_i", "s_i", "r_prev", "m_i", "d_i",
        "I_i", "b_i", "c_i", "phi",

    )

    def __init__(self, config: dict):
        self.cfg = config

        # --- structural weights w_i^k, k in {I, D, B} -----------------------
        self.w = config["weights"].copy()

        # --- statistic smoothing coefficients --------------------------------
        self.alpha = float(config.get("ema_alpha", 0.95))        # baseline EMA
        self.beta = float(config.get("threshold_beta", 0.95))    # m_i, d_i EMA
        self.epsilon = float(config.get("epsilon", 1e-6))

        # --- policy-aware importance kappa_i and decision margin lambda_i ---
        self.kappa = float(config.get("kappa", 0.85))
        self.lambda_max = float(config.get("lambda_max", 3.0))
        self.lambda_min = float(config.get("lambda_min", 1.0))
        self.lambda_i = self.lambda_max - self.kappa * (self.lambda_max - self.lambda_min)

        # --- SLA threshold and direction (vartheta_i^SLA, q_i) --------------
        self.sla_limit = config.get("sla_limit", None)
        self.sla_direction = config.get("sla_direction", "upper")
        self.gamma = float(config.get("gamma", 6.0))
        self.zeta = float(config.get("zeta", 0.5))

        # Explicit ablation switches. Defaults preserve the full PEARL path;
        # the benchmark toggles exactly one mechanism per variant.
        self.enable_sla_risk = bool(config.get("enable_sla_risk", True))
        self.enable_boundary_guards = bool(config.get("enable_boundary_guards", True))
        self.enable_transition_marker = bool(config.get("enable_transition_marker", True))
        self.protect_baseline = bool(config.get("protect_baseline", True))

        # --- heartbeat bounds H_min, H_i, H_i^act, rho_a, rho_s --------------
        self.I_min = int(config.get("heartbeat_min", 2))
        self.H_max = int(config.get("heartbeat_max", 30))
        self.H_i = max(self.I_min, int(self.H_max - self.kappa * (self.H_max - self.I_min)))
        self.H_act = int(config.get("heartbeat_active_max", max(self.I_min, self.H_i // 2)))
        self.H_act = max(self.I_min, min(self.H_act, self.H_i))
        self.rho_active = float(config.get("rho_active", 1.2))
        self.rho_stable = float(config.get("rho_stable", 1.8))

        # --- episode-control parameters (delta_calm, L_calm, d0) -------------
        self.deadband = float(config.get("deadband_ratio", 0.0))
        self.delta_calm = float(config.get("delta_calm", 0.05))
        self.L_calm = int(config.get("L_calm", 5))
        self.d0 = float(config.get("d0", 0.05))

        # --- bounded calibration length W_init --------------------------------
        self.warmup_points = int(config.get("warmup_points", 100))

        self._reset_state()
        self.commit = None
        self.sent = False

    # ------------------------------------------------------------------ #
    # Internal state management
    # ------------------------------------------------------------------ #
    def _reset_state(self):
        self.n_i = 0                # calibration counter
        self.x_prev = None          # x_i(t-1)
        self.x_last = None          # x_i^last (latest retained value)
        self.t_last_s = -1          # t_i^s (latest retention time)
        self.mu_i = None            # normal operating baseline mu_i(t-1)
        self.s_i = None             # local scale s_i(t-1)
        self.r_prev = None          # r_i(t-1), signed SLA margin
        self.m_i = None             # significance mean m_i(t)
        self.d_i = self.d0          # significance dispersion d_i(t)
        self.I_i = self.I_min       # current heartbeat interval
        self.b_i = 0                # active-episode flag
        self.c_i = 0                # calm counter
        self.phi = None            

    # ------------------------------------------------------------------ #
    # State computations
    # ------------------------------------------------------------------ #
    def _signed_margin(self, x):
        """Signed, dimensionless SLA margin r_i(t) (Eq. signed_margin)."""
        if self.sla_limit is None or self.sla_limit <= 0:
            # No configured SLA threshold: always "safely" below the boundary.
            return -1.0
        theta = float(self.sla_limit)
        denom = max(theta, self.epsilon)
        if self.sla_direction == "lower":
            return (theta - float(x)) / denom
        return (float(x) - theta) / denom

    @staticmethod
    def _sigmoid(u):
        # Numerically stable sigmoid.
        u = min(60.0, max(-60.0, u))
        return 1.0 / (1.0 + math.exp(-u))

    def _sla_risk(self, r):
        """Bounded, direction-aware SLA risk z_i^S(t) = sigma(gamma_i * r_i(t))."""
        return float(self._sigmoid(self.gamma * r))

    @staticmethod
    def _normalize(z):
        """Bounded normalization z / (1 + z) for temporal structural states."""
        z = max(float(z), 0.0)
        return z / (1.0 + z)

    def _structural_states(self, x):
        """Instantaneous, retained-drift, and baseline-deviation states."""
        zI = 0.0 if self.x_prev is None else abs(x - self.x_prev) / max(self.s_i, self.epsilon)
        zD = 0.0 if self.x_last is None else abs(x - self.x_last) / max(self.s_i, self.epsilon)
        zB = 0.0 if self.mu_i is None else abs(x - self.mu_i) / max(self.s_i, self.epsilon)
        return zI, zD, zB

    def _significance(self, x, r, zS):
        """Compute S_i(t) and O_i(t) from the current observation."""
        zI, zD, zB = self._structural_states(x)

        # Deadband: negligible relative change is treated as no structural evidence.
        if self.x_prev is not None:
            rel_change = abs(x - self.x_prev) / max(abs(self.x_prev), self.epsilon)
            if rel_change < self.deadband:
                zI = zD = zB = 0.0

        zI_t = self._normalize(zI)
        zD_t = self._normalize(zD)
        zB_t = self._normalize(zB)

        S = self.w["wI"] * zI_t + self.w["wD"] * zD_t + self.w["wB"] * zB_t
        O = self.kappa * S + (1.0 + self.zeta * self.kappa) * zS
        return O, S, (zI_t, zD_t, zB_t)

    # ------------------------------------------------------------------ #
    def _adapt(self, x, score):
        old = self.m_i
        self.m_i = self.beta * old + (1 - self.beta) * score
        self.d_i = max(self.beta * self.d_i + (1 - self.beta) * abs(score - old), 1e-4)
        self.mu_i = self.alpha * self.mu_i + (1 - self.alpha) * x
        self.s_i = max(abs(self.mu_i), self.epsilon)

    def observe(self, p):
        self.commit = None
        x, t = p.value, p.index
        r = self._signed_margin(x)
        risk = self._sla_risk(r)
        if not self.n_i:
            self.mu_i, self.s_i = x, max(abs(x), self.epsilon)
            self.m_i = (1 + self.zeta * self.kappa) * (risk if self.enable_sla_risk else 0.)
            self.n_i = 1
            self.x_prev = self.x_last = x
            self.t_last_s, self.r_prev = t, r
            return (p,)

        score = self._significance(x, r, risk)[0]
        if self.n_i < self.warmup_points:
            self._adapt(x, score)
            self.n_i += 1
            self.x_prev = self.x_last = x
            self.t_last_s, self.r_prev = t, r
            return (p,)

        active = self.b_i
        sig = score > self.m_i + self.lambda_i * self.d_i
        onset = self.enable_boundary_guards and self.r_prev < 0 <= r
        recovery = self.enable_boundary_guards and self.r_prev >= 0 > r
        critical = sig or onset or recovery
        calm = r < 0 and self._normalize(abs(x - self.x_prev) / self.s_i) <= self.delta_calm

        if onset or (sig and not active):
            self.b_i, self.c_i = 1, 0
            self.phi = (score, risk, p)
            self.sent = False
        elif active:
            best, tie, _ = self.phi
            if score > best or (score == best and risk > tie):
                self.phi = (score, risk, p)
                self.sent = False
            self.c_i = min(self.c_i + 1, self.L_calm) if calm else 0

        end = recovery or (active and self.c_i == self.L_calm)
        if critical:
            self.I_i = self.I_min
        else:
            rho = self.rho_active if score > self.m_i else self.rho_stable
            self.I_i = min(math.ceil(rho * self.I_i + 1.), self.H_i)

        gap = t - self.t_last_s
        keep = end or onset or (gap >= self.H_act if active else sig or gap >= self.I_i)
        output = (p,) if keep else ()
        if end:
            if self.enable_transition_marker and self.phi is not None:
                candidate = self.phi[2]
                self.commit = (candidate.index, t, self.sent)
                if candidate.index != t and not self.sent:
                    output = (candidate, p)
            self.b_i = self.c_i = 0
            self.phi = None
            if not recovery:
                self.mu_i, self.s_i = x, max(abs(x), self.epsilon)
                self.m_i = (1 + self.zeta * self.kappa) * risk
                self.d_i = self.d0
        if keep:
            self.x_last, self.t_last_s = x, t
            if self.phi is not None and self.phi[2] is p:
                self.sent = True
        if not end and (not self.protect_baseline or (not critical and not active)):
            self._adapt(x, score)
        self.x_prev, self.r_prev = x, r
        return output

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

import http.client,threading,queue,sqlite3,sys
from http.server import HTTPServer,BaseHTTPRequestHandler
cfg=json.loads(os.environ['CFG'])
clock=time.time_ns
log_lock=threading.Lock()
def log(kind,**kw):
    with log_lock:print(json.dumps(dict(kind=kind,t=clock(),**kw),separators=(',',':')),flush=True)
def post(host,path,body):
    conn=http.client.HTTPConnection(host,timeout=2)
    try:
        conn.request('POST',path,body)
        r=conn.getresponse()
        data=r.read()
        if r.status!=200:raise RuntimeError(r.status)
        return json.loads(data)
    finally:conn.close()

def server(handler):
    srv=HTTPServer((cfg.get('bind','0.0.0.0'),cfg['port']),handler)
    srv.timeout=.2
    print('READY',flush=True)
    return srv

class Base(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,x):
        b=json.dumps(x).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_POST(self):
        size=int(self.headers['Content-Length'])
        if self.path!='/'+cfg['token'] or not 0<size<16384:
            self.send_error(403)
            return
        self.reply(self.accept(json.loads(self.rfile.read(size))))

def source():
    uid=os.environ['POD_UID']
    class Handler(Base):
        def do_GET(self):
            if self.path=='/ready':return self.reply(True)
            i=int(self.path[1:])
            self.reply([uid,i,metric(i,uid)])
    srv=server(Handler)
    while clock()<cfg['until']:srv.handle_request()

def receiver():
    # Private in-memory database, kept open by the writer.
    uri='file:life?mode=memory&cache=shared'
    db=sqlite3.connect(uri,uri=True)
    db.execute('create table data(k text,i integer,ts integer,x real,primary key(k,i))')
    lock=threading.Lock()
    done=threading.Event()
    def watch():
        reader=sqlite3.connect(uri,uri=True)
        cursor=0
        while True:
            closing=done.is_set()
            with lock:
                rows=reader.execute('select rowid,k,i,ts,x from data where rowid>? order by rowid',(cursor,)).fetchall()
                seen=clock()
            if rows:
                cursor=rows[-1][0]
                log('hits',seen=seen,rows=rows)
            if closing:return
            done.wait(.02)
    class Handler(Base):
        def accept(self,a):
            if a=='stop':
                done.set()
                return True
            k,pts=a
            with lock,db:
                db.executemany('insert into data values(?,?,?,?)',[(k,*p) for p in pts])
            return len(pts)
    srv=server(Handler)
    th=threading.Thread(target=watch)
    th.start()
    while clock()<cfg['until'] and not done.is_set():srv.handle_request()
    done.set()
    th.join()
    log('end',rows=db.execute('select count(*) from data').fetchone()[0])

def collector():
    reg=Registry(cfg['policy'],log)
    updates=queue.Queue()
    sends=queue.Queue(256)
    path='/'+cfg['token']
    def send():
        while True:
            batch=sends.get()
            if batch is None:return
            k,i,out=batch
            body=json.dumps([k,out],separators=(',',':')).encode()
            try:
                if post(cfg['receiver'],path,body)!=len(out):raise ValueError('count')
                log('sent',stream=k,i=i,ids=[p.index for p in out],size=len(body))
            except Exception as exc:log('failed',error=repr(exc))
    sender=threading.Thread(target=send,daemon=True)
    sender.start()
    class Handler(Base):
        def accept(self,a):
            updates.put(a)
            return True
    srv=server(Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    def resources():
        with open(cfg.get('txfile','/sys/class/net/eth0/statistics/tx_bytes')) as f:tx=int(f.read())
        with open('/proc/self/statm') as f:rss=int(f.read().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024
        return dict(tx=tx,rss=rss,cpu=time.process_time_ns())
    tick=0
    origin=time.monotonic()
    while clock()<cfg['until']:
        time.sleep(max(0,origin+tick*cfg['step']-time.monotonic()))
        while not updates.empty():
            a=updates.get()
            if a=='stop':
                sends.put(None)
                sender.join(10)
                if sender.is_alive():raise RuntimeError('sender timeout')
                post(cfg['receiver'],path,b'"stop"')
                log('end',states=len(reg.states),**resources())
                return
            reg.sync(a['seq'],a['targets'])
            log('snapshot',seq=a['seq'],phase=a['phase'],active=len(reg.live),states=len(reg.states),**resources())
        for k,o in reg.live.items():
            i=reg.states[k]['n']
            conn=http.client.HTTPConnection(o['addr'],timeout=cfg.get('timeout',.10))
            try:
                conn.request('GET','/'+str(i))
                uid,j,x=json.loads(conn.getresponse().read())
                if (uid,j)!=(o['uid'],i):raise ValueError('target changed')
            except Exception as exc:
                log('miss',stream=k,i=i,tick=tick,error=repr(exc))
                continue
            finally:conn.close()
            ts=clock()
            out=reg.observe(k,uid,i,x,ts)
            log('point',stream=k,i=i,tick=tick,x=x,ts=ts,ids=[p.index for p in out])
            if out:sends.put_nowait((k,i,out))
        tick+=1
    raise RuntimeError('collector deadline')
dict(source=source,collector=collector,receiver=receiver)[cfg['role']]()
