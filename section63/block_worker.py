import psycopg,os,json,time,base64,resource
from http.server import HTTPServer,BaseHTTPRequestHandler
cfg=json.loads(os.environ['CFG']);clock=time.time_ns
db=psycopg.connect(user='postgres',dbname='pilot',autocommit=True,connect_timeout=4)
db.execute('create temporary table s63_blocks(seq integer primary key, payload bytea not null)')
def sizes():
    return list(db.execute("select pg_relation_size('s63_blocks'),pg_indexes_size('s63_blocks'),pg_total_relation_size('s63_blocks')").fetchone())
empty=sizes()
def report(**x):print(json.dumps(x),flush=True)
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    disable_nagle_algorithm=True
    def log_message(self,*args):pass
    def do_POST(self):
        if self.path!='/'+cfg['token']:self.send_error(403);return
        n=int(self.headers['Content-Length'])
        if not 0<n<16384:self.send_error(413);return
        seq=int(self.headers['X-Sequence']);body=self.rfile.read(n);rx=clock()
        db.execute('insert into s63_blocks values (%s,%s)',(seq,body))
        ack=clock();reply=json.dumps([rx,ack]).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(reply)));self.end_headers()
        self.wfile.write(reply)
        report(seq=seq,size=n,rx=rx,ack=ack,cpu=time.process_time_ns())
server=HTTPServer(('0.0.0.0',8080),Handler);server.timeout=.5
report(begin=clock(),cpu=time.process_time_ns(),empty=empty)
print('READY',flush=True)
while clock()<cfg['until']:server.handle_request()
data=[(i,base64.b64encode(bytes(b)).decode()) for i,b in db.execute('select seq,payload from s63_blocks order by seq')]
logical=db.execute('select sum(pg_column_size(t)) from s63_blocks t').fetchone()[0]
steady_logical=db.execute('select sum(pg_column_size(t)) from s63_blocks t where seq>=100').fetchone()[0]
report(done=clock(),steady_logical=steady_logical,cpu=time.process_time_ns(),rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
       sizes=sizes(),logical=logical,snapshot=data)
