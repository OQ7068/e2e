import psycopg,time,os,json,sys,resource
from http.server import BaseHTTPRequestHandler,HTTPServer
cfg=json.loads(os.environ['CFG'])
db=psycopg.connect(user='postgres',dbname='pilot',autocommit=True,connect_timeout=4)
clock=time.time_ns
run=cfg['run']
def report(**kw):
    print(json.dumps(kw),flush=True)
if cfg['method']=='watch':
    # Each method has a single writer, use a separate high-water mark per method.
    cursor={m:0 for m in cfg['methods']}
    print('READY')
    last=None
    while clock()<cfg['until']:
        started=clock()
        data=db.execute('select method,idx,serial_id from points where run=%s and serial_id>%s order by serial_id',
                        (run,min(cursor.values()))).fetchall()
        end=clock()
        hits=[]
        for m,i,n in data:
            if m in cursor and n>cursor[m]:
                cursor[m]=n
                hits.append((m,i))
        if hits: report(previous_start=last,start=started,visible=end,hits=hits)
        last=started
        time.sleep(max(0,.02-(clock()-started)/1e9))
    sys.exit()

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    disable_nagle_algorithm=True
    def log_message(self,*args): pass
    def do_POST(self):
        size=int(self.headers['Content-Length'])
        if not 0<size<8192 or self.path!='/'+cfg['token']:
            self.send_error(403)
            return
        body=self.rfile.read(size)
        received=clock()
        r,m,s,points=json.loads(body)
        m=m.rstrip()
        if (r,m,s)!=(run,cfg['method'],cfg['stream']):
            self.send_error(400)
            return
        count=0
        try:
            with db.transaction():
                for i,ts,v in points:
                    key=(r,m,s,i)
                    added=db.execute('insert into points(run,method,stream,idx,obs,val,received) values(%s,%s,%s,%s,%s,%s,%s) on conflict do nothing',(*key,ts,v,received)).rowcount
                    if not added:
                        old=db.execute('select obs,val from points where run=%s and method=%s and stream=%s and idx=%s',key).fetchone()
                        if old!=(ts,v): raise ValueError('conflict')
                    count+=added
        except ValueError:
            report(rejected=True,received=received)
            self.send_error(409)
            return
        ack=clock()
        response=json.dumps([received,ack,count]).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(response)))
        self.end_headers()
        self.wfile.write(response)
        report(received=received,ack=ack,new=count,ids=[p[0] for p in points],cpu=time.process_time_ns(),
               rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
server=HTTPServer(('0.0.0.0',8080),Handler)
server.timeout=.5
report(begin=clock(),cpu=time.process_time_ns())
print('READY')
while clock()<cfg['until']:
    server.handle_request()
