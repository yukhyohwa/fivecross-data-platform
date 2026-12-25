import csv
import gzip
import hashlib
import http.client
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import Workbook
from harness.core import Store,Error,safe_path
from harness.query import Queries,validate_sql,METHOD_FIELDS
from harness.server import make_server
ROOT=Path(__file__).resolve().parents[1]

class QueryTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.harness/test-tmp';base.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.tmp.name)
        self.backup=self.root/'backup';self.backup.mkdir()
        self.payload=b'category,amount\na,2\na,3\nb,7\n'
        (self.backup/'rows.csv').write_bytes(self.payload)
        with gzip.open(self.backup/'rows.csv.gz','wb') as f:f.write(self.payload)
        pq.write_table(pa.table({'category':['a','a','b'],'amount':[2,3,7]}),self.backup/'rows.parquet')
        db=sqlite3.connect(self.backup/'rows.sqlite');db.execute('CREATE TABLE rows(category TEXT,amount INT)');db.executemany('INSERT INTO rows VALUES(?,?)',[('a',2),('a',3),('b',7)]);db.commit();db.close()
        sources=[dict(id='aliyun-backup',role='backup',root=str(self.backup))]
        (self.root/'config.json').write_text(json.dumps(dict(sources=sources)),encoding='utf-8')
        self.s=Store(self.root);self.s.scan();self.q=Queries(self.s)
        self.assets={a['name']:a['id'] for a in self.s.assets()['items']}
    def tearDown(self):
        for _ in range(200):
            if not self.q.active:break
            time.sleep(.1)
        self.tmp.cleanup()
    def completed(self,filename='rows.csv',sql='SELECT category,SUM(amount) AS total FROM input GROUP BY category ORDER BY category',**options):
        r=self.q.submit(dict(source='local',asset_id=self.assets[filename],sql=sql,**options))
        for _ in range(200):
            r=self.q.get(r['id'])
            if r['state'] not in ('queued','running'):break
            time.sleep(.1)
        self.assertEqual(r['state'],'completed',r);return r
    def test_parser_negative_security(self):
        bad=['DELETE FROM input','SELECT 1; DROP TABLE input','COPY input TO \'x.csv\'','ATTACH \'x.db\'','PRAGMA database_list','SELECT * FROM read_csv(\'https://evil/a.csv\')','SELECT * FROM \'C:/secret.csv\'','SELECT read_blob(\'secret\')','SELECT * FROM sqlite_scan(\'a\',\'b\')','SELECT getenv(\'PATH\')','SELECT * FROM information_schema.tables','SELECT * FROM input INTO OUTFILE \'x\'','WITH x AS (DELETE FROM input RETURNING *) SELECT * FROM x','SELECT pg_sleep(4)','SELECT dblink(\'x\',\'y\')','SELECT * FROM input FOR UPDATE','SELECT * FROM (read_parquet(\'x\'))','SELECT * FROM query(\'SELECT 1\')']
        for sql in bad:
            with self.subTest(sql=sql),self.assertRaises(Error):validate_sql(sql,'local')
        for source in ('thinkingdata','odps','hologres'):
            for sql in ('SELECT 1; DELETE FROM t','SELECT custom_remote_function(1)','SELECT pg_read_file(\'x\')'):
                with self.subTest(source=source,sql=sql),self.assertRaises(Error):validate_sql(sql,source)
        validate_sql('WITH x AS (SELECT COUNT(*) n FROM input) SELECT n FROM x','local')
    def test_generated_sqlite_date_modifier_is_repaired_for_local_duckdb(self):
        sql="""WITH RECURSIVE days(day) AS (
            SELECT DATE('2020-04-27')
            UNION ALL
            SELECT DATE(day, '+1 day') FROM days WHERE day < DATE '2020-04-29'
        ) SELECT day FROM days ORDER BY day"""
        with self.assertRaisesRegex(Error,'DuckDB'):
            validate_sql(sql,'local')
        repaired=validate_sql(sql,'local',repair_local_dates=True)
        result=self.completed(sql=repaired)
        self.assertEqual(self.q.preview(result['id'])['rows'],[['2020-04-27'],['2020-04-28'],['2020-04-29']])
        with self.assertRaisesRegex(Error,'DuckDB'):
            validate_sql("SELECT DATE(DATE '2020-04-27', 'UTC')", 'local', repair_local_dates=True)
    def test_local_bounded_calendar_series(self):
        series = "generate_series(DATE '2020-07-29', DATE '2020-07-31', INTERVAL '1 day')"
        result = self.completed(sql=f"""WITH calendar AS (
            SELECT CAST(day AS DATE) AS day FROM {series} AS dates(day)
        ), daily AS (
            SELECT DATE '2020-07-30' AS day, SUM(amount) AS revenue FROM input
        ) SELECT day, revenue FROM calendar LEFT JOIN daily USING (day) ORDER BY day""")
        self.assertEqual(self.q.preview(result['id'])['rows'],
                         [['2020-07-29', ''], ['2020-07-30', '12'], ['2020-07-31', '']])
        validate_sql(f'SELECT UNNEST({series}) AS day', 'local')
        validate_sql(f'SELECT * FROM UNNEST({series}) AS dates(day)', 'local')
        for sql in (
            f'SELECT * FROM main.{series}',
            'SELECT * FROM generate_series(1, 10000000)',
            "SELECT * FROM generate_series(DATE '2020-07-29', CURRENT_DATE, INTERVAL '1 day')",
            "SELECT * FROM generate_series(DATE '2020-07-29', DATE '2400-07-31', INTERVAL '1 day')",
            "SELECT * FROM generate_series(DATE '2020-07-29', DATE '2020-07-31', INTERVAL '1 second')",
            "SELECT * FROM generate_series(DATE '2020-07-32', DATE '2020-07-31', INTERVAL '1 day')",
            'SELECT * FROM UNNEST([1, 2])',
        ):
            with self.subTest(sql=sql), self.assertRaises(Error):
                validate_sql(sql, 'local')
        with self.assertRaises(Error):
            validate_sql(f'SELECT * FROM {series}', 'hologres')
    def test_formats_and_fresh_runs(self):
        ids=[]
        for name in self.assets:
            r=self.completed(name);ids.append(r['id']);self.assertEqual(self.q.preview(r['id'])['rows'],[['a','5'],['b','7']])
            _,p=self.q.result(r['id']);self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r['sha256'])
        self.assertEqual(len(ids),len(set(ids)));self.assertEqual((self.backup/'rows.csv').read_bytes(),self.payload)
    def test_xlsx_reads_selected_worksheet_as_input_without_writing_workbook(self):
        book=Workbook()
        book.active.title='说明'
        book.active.append(['note'])
        sheet=book.create_sheet('收入')
        sheet.append(['category','amount'])
        sheet.append(['a',2.5])
        sheet.append(['a',3])
        path=self.backup/'history.xlsx'
        book.save(path)
        book.close()
        original=path.read_bytes()
        self.s.scan()
        self.assets['history.xlsx']=next(a['id'] for a in self.s.assets()['items'] if a['name']=='history.xlsx')
        aid=self.assets['history.xlsx']
        self.assertEqual(self.q.worksheets(aid),['说明','收入'])
        with self.assertRaisesRegex(Error,'工作表'):
            self.q.submit(dict(source='local',asset_id=aid,sql='SELECT * FROM input'))
        result=self.completed('history.xlsx',worksheet='收入')
        self.assertEqual(self.q.preview(result['id'])['rows'],[['a','5.5']])
        self.assertEqual(result['receipt']['metadata']['worksheet'],'收入')
        self.assertEqual(path.read_bytes(),original)
    def test_paths_source_mutation_and_route(self):
        for aid in ('../rows.csv','C:/secret.csv','https://evil/x'):
            with self.assertRaises(Error):self.q.submit(dict(source='local',asset_id=aid,sql='SELECT 1'))
        with self.assertRaises(Error):safe_path(self.backup,'../config.json')
        with self.assertRaises(Error):self.q.submit(dict(source='odps',region='wrong',project='wrong',sql='SELECT 1'))
        (self.backup/'rows.csv').write_bytes(b'changed')
        with self.assertRaises(Error):self.q.submit(dict(source='local',asset_id=self.assets['rows.csv'],sql='SELECT 1'))
    def test_validation_method_gate_and_tamper(self):
        r=self.completed();rid=r['id'];fields=dict(title='Reusable aggregate method',**{k:'Test methodology, not current report numbers.' for k in METHOD_FIELDS})
        with self.assertRaises(Error):self.q.promote(rid,fields)
        with self.assertRaises(Error):self.q.validate(rid,dict(confirmed=False,reviewer='test',note='test'))
        self.q.validate(rid,dict(confirmed=True,reviewer='Automated fixture only',note='Fixture assertions; not a real user approval'))
        with self.assertRaises(Error):self.q.promote(rid,dict(title='Missing fields'))
        case=self.q.promote(rid,fields);dest=self.root/case['path'];self.assertEqual(sorted(x.name for x in dest.iterdir()),['README.md','manifest.json'])
        self.assertNotIn('result.csv',(dest/'README.md').read_text())
        self.assertEqual(self.s.record(case['id'],'method_case')['run_id'],rid)
        with self.assertRaises(Error):self.s.promote(dict(target='cases'))
        (self.root/r['path']/'result.csv').write_text('tampered')
        with self.assertRaises(Error):self.q.preview(rid)
        with self.assertRaises(Error):self.q.promote(rid,fields)

    def test_extract_review_and_publish_only_approved_knowledge(self):
        from harness.curation import draft, stage
        from harness.knowledge import browse, detail, search

        run = self.completed(game='sample',version='tw',
                             sql="SELECT category, SUM(amount) AS total FROM input WHERE category <> 'one-off-filter' GROUP BY 1")
        self.q.save(dict(run, question='按类别比较收入', analysis={
            'summary':'样例总额 9999', 'composition':[{'name':'a'}], 'caveats':['先核对日期覆盖。'],
        }))
        sql = draft(self.q,run['id'],'sql')
        self.assertEqual(sql['text'],run['sql'])
        with self.assertRaises(Error):
            stage(self.q,run['id'],dict(kind='sql',title='写入测试',text='DELETE FROM input'))
        candidate = stage(self.q,run['id'],dict(kind='sql',title='示例汇总',text=sql['text']))
        self.assertEqual(candidate['state'],'draft')
        self.assertEqual(browse(self.s,q='示例汇总')['total'],0)
        self.s.review(candidate['id'],dict(state='approved',review_note='已核对示例 SQL 和来源。'))
        self.assertEqual(browse(self.s,q='示例汇总')['total'],1)
        entry = self.s.promotion_detail(candidate['id'])['knowledge']
        self.assertEqual(detail(self.s,entry['id'])['run_id'],run['id'])
        self.assertEqual(search(self.s,'sample','tw',source='local')[0]['title'],'示例汇总')

        method_draft = draft(self.q,run['id'],'method')
        evidence = method_draft['evidence']
        self.assertEqual(evidence['file'],'rows.csv')
        self.assertEqual(evidence['tables'],['input'])
        self.assertEqual(evidence['dimensions'],['category'])
        self.assertEqual(evidence['filters'],['category'])
        self.assertEqual(evidence['aggregates'],['SUM(amount)'])
        self.assertEqual(evidence['analysis']['summary'],'样例总额 9999')
        text = method_draft['text']
        self.assertIn('按类别比较收入',text)
        self.assertIn('对齐分母与分组',text)
        self.assertNotIn('样例总额 9999',text)
        self.assertNotIn('one-off-filter',text)
        method = stage(self.q,run['id'],dict(kind='method',title='示例方法',text=text))
        self.assertEqual(browse(self.s,layer='reviewed-method')['total'],0)
        self.s.review(method['id'],dict(state='rejected'))
        self.assertEqual(browse(self.s,q='示例方法')['total'],0)
        revised = stage(self.q,run['id'],dict(kind='method',title='示例方法',text=text+'\n\n核对日期。'))
        self.s.review(revised['id'],dict(state='approved',review_note='已核对方法口径。'))
        self.assertEqual(browse(self.s,q='示例方法',layer='cases')['total'],1)
        self.assertEqual([item['title'] for item in browse(self.s,layer='reviewed-method')['items']],['示例方法'])
    def test_empty_and_failed_no_download(self):
        r=self.completed(sql='SELECT * FROM input WHERE amount<0');self.assertEqual(self.q.preview(r['id'])['total'],0)
        r=self.q.submit(dict(source='local',asset_id=self.assets['rows.csv'],sql='SELECT missing_column FROM input'))
        for _ in range(200):
            r=self.q.get(r['id'])
            if r['state']=='failed':break
            time.sleep(.1)
        self.assertEqual(r['state'],'failed')
        with self.assertRaises(Error):self.q.result(r['id'])
    def test_row_cap_fails_closed(self):
        joins=' CROSS JOIN '.join('input '+chr(97+i) for i in range(11))
        r=self.q.submit(dict(source='local',asset_id=self.assets['rows.csv'],sql='SELECT a.amount FROM '+joins))
        for _ in range(200):
            r=self.q.get(r['id'])
            if r['state']=='failed':break
            time.sleep(.1)
        self.assertEqual(r['state'],'failed',r)
        self.assertIn('cap',r['error'].lower())
        with self.assertRaises(Error):self.q.result(r['id'])
    def test_http_query_contract(self):
        server=make_server(self.s,0);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        def req(method,path,body=None,headers=None):
            c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=10)
            h={'Content-Type':'application/json'};h.update(headers or {})
            c.request(method,path,body=json.dumps(body) if body is not None else None,headers=h);r=c.getresponse();data=r.read();status=r.status;c.close();return status,data
        try:
            status,raw=req('POST','/api/runs',dict(source='local',asset_id=self.assets['rows.csv'],sql='SELECT SUM(amount) total FROM input'));self.assertEqual(status,202);rid=json.loads(raw)['id']
            for _ in range(200):
                status,raw=req('GET','/api/runs/'+rid)
                if json.loads(raw)['state'] in ('completed','failed'):break
                time.sleep(.1)
            self.assertEqual(json.loads(raw)['state'],'completed',raw)
            status,raw=req('GET','/api/runs/'+rid+'/result');self.assertEqual(json.loads(raw)['rows'],[['12']])
            self.assertEqual(req('GET','/api/runs/'+rid+'/download')[0],200)
            self.assertEqual(req('POST','/api/runs/'+rid+'/promote',dict(title='x'))[0],409)
            self.assertEqual(req('POST','/api/runs',dict(source='local',sql='DROP TABLE input'))[0],400)
            self.assertEqual(req('GET','/api/query-sources',headers={'Origin':'https://evil.test'})[0],403)
            self.assertNotIn(b'credentials',req('GET','/api/query-sources')[1])
        finally:server.shutdown();server.server_close();th.join()
if __name__=='__main__':unittest.main()
