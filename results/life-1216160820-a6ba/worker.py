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
