import hashlib
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from harness.core import Store,Error,QUALITY,MAX_TEXT,safe_path
from harness.server import make_server

ROOT=Path(__file__).resolve().parents[1]

class HarnessTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.harness'/'test-tmp';base.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.tmp.name)
        self.src=self.root/'sources'/'adhoc';self.src.mkdir(parents=True)
        self.backup=self.root/'sources'/'backup';(self.backup/'games').mkdir(parents=True)
        (self.src/'query.sql').write_text('SELECT 42 AS metric;\n',encoding='utf-8')
        (self.src/'result.csv').write_text('account,password\nPRIVATE,1234\n',encoding='utf-8')
        (self.src/'.env').write_text('SECRET',encoding='utf-8')
        (self.src/'session.json').write_text('{}',encoding='utf-8')
        (self.src/'huge.md').write_text('x'*(MAX_TEXT+1),encoding='utf-8')
        (self.src/'binary.txt').write_bytes(b'bad\x00text')
        (self.backup/'games'/'sample.md').write_text('PRIVATE backup sample',encoding='utf-8')
        self.store=Store(self.root,[dict(id='adhoc',root=str(self.src),role='adhoc',label='adhoc'),dict(id='aliyun-backup',root=str(self.backup),role='backup',label='backup')]);self.store.scan()
        self.aid=self.store.assets(kind='sql')['items'][0]['id']
    def tearDown(self):
        import gc;gc.collect();self.tmp.cleanup()
    def candidate(self):
        return self.store.promote(dict(asset_ids=[self.aid],title='Metric',target='sql-library',metadata={k:'checked' for k in ['game','version','engine','tables','date_scope','currency','exclusions','verification']}))
    def test_index_privacy_and_preview(self):
        self.assertEqual(self.store.assets()['total'],5)
        self.assertEqual(self.store.assets(q='PRIVATE')['total'],0)
        self.assertEqual(self.store.assets(q="' OR 1=1 --")['total'],0)
        self.assertEqual(self.store.detail(self.aid)['preview'],(self.src/'query.sql').read_bytes().decode())
        for a in self.store.assets()['items']:
            if a['id']!=self.aid:self.assertFalse(a['preview_available'])
    def test_incremental_remove_stable_ids(self):
        result=self.store.scan();self.assertEqual(result['updated'],0);self.assertEqual(result['added'],0)
        (self.src/'query.sql').write_text('SELECT 43 AS metric;',encoding='utf-8');self.assertEqual(self.store.scan()['updated'],1)
        self.assertEqual(self.store.assets(kind='sql')['items'][0]['id'],self.aid)
        (self.src/'query.sql').unlink();self.assertEqual(self.store.scan()['removed'],1)
    def test_promotion_review_export_and_task(self):
        original=(self.src/'query.sql').read_bytes();p=self.candidate()
        self.assertEqual(p['status'],'draft')
        with self.assertRaises(Error):self.store.export(p['id'])
        with self.assertRaises(Error):self.store.review(p['id'],dict(status='approved'))
        self.store.review(p['id'],dict(status='approved',note='Reviewed SQL and supplied evidence'))
        out=self.store.export(p['id']);dest=self.root/out['path']
        manifest=json.loads((dest/'manifest.json').read_text(encoding='utf-8'))
        for f in manifest['files']:self.assertEqual(hashlib.sha256((dest/f['path']).read_bytes()).hexdigest(),f['sha256'])
        self.assertEqual((self.src/'query.sql').read_bytes(),original)
        self.assertEqual(sorted(p.name for p in self.src.iterdir()),['.env','binary.txt','huge.md','query.sql','result.csv','session.json'])
        t=self.store.task(dict(title='Question',question='What changed?',scope='TC day 1',asset_ids=[self.aid]));self.assertTrue((self.root/t['path']/'task.json').is_file())
        self.assertEqual(len(self.store.detail(self.aid)['tasks']),1)
    def test_quality_and_tampering(self):
        p=self.store.promote(dict(asset_ids=[self.aid],title='Draft',target='sql-library'))
        with self.assertRaises(Error):self.store.review(p['id'],dict(state='approved',review_note='yes'))
        self.store.review(p['id'],dict(state='approved',review_note='yes',quality={k:'explicit' for k in QUALITY}))
        (self.root/p['candidate_path']/p['provenance'][0]['file']).write_text('SELECT 0',encoding='utf-8')
        with self.assertRaises(Error):self.store.export(p['id'])
    def test_traversal_and_source_change(self):
        with self.assertRaises(Error):safe_path(self.src,'../outside')
        (self.src/'query.sql').write_text('SELECT 100',encoding='utf-8')
        self.assertIn('changed',self.store.detail(self.aid)['preview_reason'])
        with self.assertRaises(Error):self.candidate()
    def test_links(self):
        (self.src/'copy.sql').write_bytes((self.src/'query.sql').read_bytes());self.store.scan()
        self.assertEqual(self.store.detail(self.aid)['links'][0]['type'],'exact-content')
    def test_symlink(self):
        try:os.symlink(self.backup,self.src/'link',target_is_directory=True)
        except OSError:self.skipTest('OS does not permit symlink creation')
        self.store.scan();self.assertFalse(any(a['path'].startswith('link/') for a in self.store.assets()['items']))
        with self.assertRaises(Error):safe_path(self.src,'link/games/sample.md')
    def test_http(self):
        server=make_server(self.store,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            def req(method,path,body=None,headers=None):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=10);c.request(method,path,body=body,headers=headers or {});r=c.getresponse();result=(r.status,json.loads(r.read()));c.close();return result
            self.assertEqual(req('GET','/api/assets')[0],200)
            self.assertEqual(req('GET','/api/assets/'+self.aid)[1]['id'],self.aid)
            self.assertEqual(req('GET','/api/assets?limit=bad')[0],400)
            self.assertEqual(req('POST','/api/scan','{}',{'Content-Type':'application/json','Origin':'https://evil.test'})[0],403)
            self.assertEqual(req('POST','/api/scan','{}',{'Content-Type':'text/plain'})[0],400)
            self.assertEqual(req('POST','/api/scan','[]',{'Content-Type':'application/json'})[0],400)
            self.assertEqual(req('POST','/api/scan','x'*131073,{'Content-Type':'application/json'})[0],413)
            status,t=req('POST','/api/tasks',json.dumps(dict(title='HTTP',question='Why?',scope='Local',asset_ids=[self.aid])),{'Content-Type':'application/json'})
            self.assertEqual(status,201);self.assertEqual(req('GET','/api/tasks')[1]['items'][0]['id'],t['id'])
            self.assertEqual(req('GET','/../../config.json')[0],404)
            self.assertEqual(req('GET','/api/stats',headers={'Host':'evil.test'})[0],403)
        finally:server.shutdown();server.server_close();thread.join()

    @unittest.skipUnless(os.name=='nt','Windows junction check')
    def test_junction_rejected(self):
        import subprocess
        link=self.src/'junction'
        result=subprocess.run(['cmd','/c','mklink','/J',str(link),str(self.backup)],capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        try:
            self.store.scan()
            self.assertFalse(any(a['path'].startswith('junction/') for a in self.store.assets()['items']))
            with self.assertRaises(Error):safe_path(self.src,'junction/games/sample.md')
        finally:os.rmdir(link)

if __name__=='__main__':unittest.main()
