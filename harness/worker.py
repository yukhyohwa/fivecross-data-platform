"""Isolated bounded worker: stdout/stderr are discarded to avoid provider secret leaks."""
import csv
import hashlib
import json
import os
import sys
from .core import Store,Error,now
from .query import validate_sql,MAX_ROWS,MAX_BYTES
from .connectors import local_query,cloud_query
from .routing import validate_identity,validate_tables

def main():
    s=Store(os.environ.get('HARNESS_ROOT'));r=s.record(sys.argv[1],'run');dest=s.local(r['path']);receipt=dict(ok=False,run_id=r['id'],started_at=now())
    try:
        if r.get('portfolio'):
            from .portfolio import REPORT, collect
            if r['source'] != 'thinkingdata' or r['region'] != 'global' or r['portfolio'].get('report') != REPORT:
                raise Error('无效的跨项目月报路由')
            columns,rows,meta=collect(s,r,cloud_query)
        else:
            validate_sql(r['sql'],r['source'])
            mapping=validate_identity(s.root,r)
            validate_tables(r['sql'],r,mapping)
            columns,rows,meta=(local_query if r['source']=='local' else cloud_query)(s,r)
        if len(rows)>MAX_ROWS or len(rows)>=1000000:raise Error('Result cap exceeded; narrow or partition query; no partial success')
        if not columns or any(len(row)!=len(columns) for row in rows):raise Error('Invalid result shape')
        p=s.local(r['path']+'/result.csv')
        with p.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(columns)
            # CSV is raw data; consumers must import as text, never evaluate spreadsheet formulae.
            writer.writerows(rows)
        if p.stat().st_size>MAX_BYTES:raise Error('Result exceeds 32 MiB; narrow query')
        raw=p.read_bytes()
        with p.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f);assert next(reader)==list(columns);count=sum(1 for _ in reader)
        if count!=len(rows):raise Error('CSV readback mismatch')
        receipt.update(ok=True,row_count=count,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),metadata=meta)
    except Error as e:receipt['error']=str(e)
    except Exception as e:
        # Provider errors can contain credentials, SQL data, URLs and hosts; expose class only.
        if r['source']=='local':
            receipt['error']='本地 DuckDB 执行失败（'+type(e).__name__+'）。请核对所选备份与 SQL。'
        else:
            receipt['error']='Connector failed ('+type(e).__name__+'); verify credentials, source route, network and SQL. Provider payload suppressed.'
    receipt['finished_at']=now()
    s.local(r['path']+'/receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
