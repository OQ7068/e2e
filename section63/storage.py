"""Repack saved rows into session-local temporary tables; never change the source tables."""
import sys,json,re,base64
from pathlib import Path
from common import read,lines,table,save
sys.path.insert(0,str(Path('short').resolve()))
from cluster import k
out=Path(sys.argv[1])
runs=[('full','short-1215165405-m1f'),('guard','short-1215165405-m1g'),('tel','short-1215165405-m1t')]
runs += [(m,'short-1216131513-x'+s) for m,s in [('adap','a'),('dmp','d'),('perf','p'),('chg','c')]]
runs += [(m,read(out/(m+'.json'))['run']) for m in ('fixed','sdt')]
for m,run in runs:assert re.fullmatch('[a-z0-9-]+',run) and re.fullmatch('[a-z]+',m)
sql=[]
def add_table(name,kind,insert,tag):
    sql.append(f'create temporary table {name} {kind};')
    def query(stage):
        sql.append(f"""select 'S63|'||json_build_object('method','{tag[0]}','window','{tag[1]}',
        'stage','{stage}','rows',count(*),'logical_bytes',coalesce(sum(pg_column_size(t)),0),
        'table_bytes',pg_relation_size('pg_temp.{name}'),'index_bytes',pg_indexes_size('pg_temp.{name}'),
        'total_bytes',pg_total_relation_size('pg_temp.{name}'))::text from {name} t;""")
    query('empty');sql.append(insert+';');query('loaded')
for j,(m,run) in enumerate(runs):
    for window,cut in [('full',0),('steady',100)]:
        name=f's63_p{j}_{window}'
        add_table(name,'(like points including all)',
            f"insert into {name} select * from points where run='{run}' and method='{m}' and idx>={cut} order by serial_id",
            (m,window))
snapshot=lines(out/'csmon/recv.jsonl')[-1]['snapshot']
for window,cut in [('full',0),('steady',100)]:
    name='s63_block_'+window
    values=','.join(f"({int(i)},decode('{base64.b64decode(b).hex()}','hex'))" for i,b in snapshot if int(i)>=cut)
    add_table(name,'(seq integer primary key,payload bytea not null)',f'insert into {name} values {values}',('csmon',window))
result=k('exec','-i','pilot-pg','--','psql','-XAtq','-v','ON_ERROR_STOP=1','-U','postgres','-d','pilot','-f','-',data='\n'.join(sql)+'\n')
rows=[json.loads(s[4:]) for s in result.splitlines() if s.startswith('S63|')]
assert len(rows)==(len(runs)+1)*2*2
for r in rows:
    assert r['stage']=='empty' or r['rows']>0
table(out/'storage.csv',rows)
save(out/'storage-check.json',dict(tables=(len(runs)+1)*2,rows=len(rows),
    scope='session-local temporary tables, copied structure and indexes for point rows; bytea block snapshot separately',
    limitations='page granularity, temporary tables and small snapshots; excludes WAL and production write amplification'))
print('temporary snapshot tables',len(runs)*2+2,'PASS')
