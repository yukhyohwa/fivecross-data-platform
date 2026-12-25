"""Regression coverage for observed handoff failures; no live provider calls."""
import hashlib
import json
import os
import gzip
from types import SimpleNamespace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from harness.core import Store,Error
from harness.query import Queries
from harness.ai import AI
from harness.routing import validate_identity,validate_tables
from harness.context_pack import assemble
from harness.connectors import thinkingdata_cli_query,public_sources,cli_host,cli_status,cloud_query
import harness.knowledge as knowledge

ROOT=Path(__file__).resolve().parents[1]

class ResumeContracts(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.harness/test-tmp';base.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.tmp.name)
        self.mapping=dict(game='demo',version='kr',source='thinkingdata',region='global',project='24',event_project='24')
        (self.root/'config.json').write_text(json.dumps(dict(sources=[],provider_routes=[self.mapping])),encoding='utf-8')
        self.s=Store(self.root);self.q=Queries(self.s)
        self.q.sources=lambda:[dict(source='thinkingdata',region='global',project='1',adapter='cli'),dict(source='thinkingdata',region='global',project='24',adapter='cli')]
    def tearDown(self):self.tmp.cleanup()

    def test_project_identity_cannot_be_overridden_by_default(self):
        with self.assertRaisesRegex(Error,'Provider project'):
            self.q.submit(dict(self.mapping,project='1',sql='SELECT 1',auto=True))
        with patch('harness.query.threading.Thread'):
            r=self.q.submit(dict(self.mapping,sql='SELECT 1',category='schema',auto=True))
        self.assertEqual((r['project'],r['game'],r['version'],r['category']),('24','demo','kr','schema'))
        self.assertEqual(self.s.record(r['id'],'run')['provider_route'],self.mapping)

    def test_physical_route_checks_ignore_literal_comment_spoofs(self):
        for sql in ("SELECT * FROM ta.v_event_1 -- ta.v_event_24", "SELECT 'ta.v_event_24' FROM ta.v_event_1", 'SELECT * FROM user_result_cluster_18', 'SELECT * FROM ta_dim.dim_18_0_1'):
            with self.assertRaises(Error):validate_tables(sql,self.mapping,self.mapping)
        validate_tables('WITH x AS (SELECT * FROM ta.v_event_24) SELECT * FROM x',self.mapping,self.mapping)
        validate_tables('SELECT 1',self.mapping,self.mapping)
        with self.assertRaises(Error):validate_tables('SELECT 692.33 AS revenue',dict(self.mapping,auto=True,category='payment'),self.mapping)
        with self.assertRaises(Error):validate_identity(self.root,dict(self.mapping,game='unmapped',auto=True))

    def test_worker_preserves_auth_identity_and_uses_local_temp(self):
        with patch('harness.query.threading.Thread'):
            r=self.q.submit(dict(self.mapping,sql='SELECT 1'))
        with patch.dict(os.environ,{'APPDATA':'auth-roaming','LOCALAPPDATA':'auth-local','USERPROFILE':'auth-profile','HOME':'auth-home'}),patch('harness.query.subprocess.Popen') as popen:
            popen.return_value.returncode=1
            self.q.execute(r['id'])
        env=popen.call_args.kwargs['env']
        self.assertEqual([env[x] for x in ('APPDATA','LOCALAPPDATA','USERPROFILE','HOME')],['auth-roaming','auth-local','auth-profile','auth-home'])
        self.assertTrue(Path(env['TEMP']).is_relative_to(self.s.local('.harness')))

    def test_all_layers_long_readme_and_exact_excerpt_hashes(self):
        texts={'database':'Game route ta.v_event_24\n\n'+'Income definition.\n\n'*700,
               'methodology':'Payment cohort and denominator reasoning.',
               'cases':'# Historical method\n\nRevenue verification and missing exchange handling.\n\n'+'More method.\n\n'*1300,
               'sql':'SELECT COUNT(*) FROM ta.v_event_24'}
        entries=[]
        for layer,text in texts.items():
            original=self.root/f'{layer}.md'
            original.write_bytes(text.encode())
            entries.append(dict(layer=layer,text=text,source=str(original),source_path=layer+'/README.md',sha256=hashlib.sha256(text.encode()).hexdigest(),game='demo',version='kr'))
        path=self.s.local('.harness/knowledge/entries.json');path.parent.mkdir(parents=True);path.write_text(json.dumps(entries),encoding='utf-8')
        with patch('harness.context_pack.load',return_value=entries):
            refs,audit=assemble(self.s,dict(items=entries),dict(self.mapping,category='payment'),lambda s:s)
        self.assertEqual(audit['missing_layers'],[])
        for ref in refs:
            original=next(e['text'] for e in entries if e['source']==ref['source'])
            for seg in ref['segments']:
                self.assertEqual(seg['sha256'],hashlib.sha256(original[seg['start']:seg['end']].encode()).hexdigest())
        self.assertTrue(next(r for r in refs if r['layer']=='cases')['excerpted'])

    def test_source_and_version_filters_and_business_prose(self):
        entries=[dict(layer='sql',game='demo',version=v,dialect=d,source_path='x',text='SELECT 1') for v,d in [('kr','trino'),('kr','maxcomputer'),('tw','trino'),('unversioned','trino')]]
        with patch('harness.knowledge.load',return_value=entries):
            selected=knowledge.search(self.s,'demo','kr',source='thinkingdata')
        self.assertEqual(len(selected),1);self.assertEqual(selected[0]['dialect'],'trino')
        prose='Compare retention with the same cohort from the prior period.\nUse pay_amount only as an external example.'
        cleaned=knowledge.sanitize_method(prose)
        self.assertIn('same cohort from the prior period',cleaned);self.assertIn('external example',cleaned);self.assertNotIn('pay_amount',cleaned)

    def test_china_route_uses_cli_and_china_host(self):
        mapping=dict(game='jump_assemble',version='cn',source='thinkingdata',region='china',project='4',event_project='4')
        (self.root/'config.json').write_text(json.dumps(dict(sources=[],provider_routes=[mapping])),encoding='utf-8')
        (self.root/'ae.config.json').write_text(json.dumps({'host':'https://overseas.example','chinaHost':'https://china.example'}),encoding='utf-8')
        (self.root/'.env').write_text('THINKINGDATA_CLI_CONFIG=ae.config.json\n',encoding='utf-8')
        sources=public_sources(self.root)
        cn=[s for s in sources if s['source']=='thinkingdata' and s['region']=='china']
        self.assertTrue(cn);self.assertTrue(all(s['adapter']=='cli' for s in cn))
        self.assertEqual(cli_status(self.root,'china')['host'],'https://china.example')
        self.assertTrue(cli_status(self.root,'china')['project_configured'])
        with self.assertRaisesRegex(Error,'AE CLI'):
            cloud_query(self.s,dict(mapping,adapter='browser'))
        run=dict(mapping,path='workspace/adhoc/runs/cn-fixture',sql='SELECT 1 AS probe',adapter='cli',provider_route=mapping)
        calls=[]
        def call(args,**kwargs):
            calls.append(args)
            if args[1:3]==['auth','status']:data={'authenticated':True}
            elif args[1:3]==['capability','run']:data={'run_id':'cn-run','artifact_id':'cn-artifact'}
            else:
                Path(args[args.index('--output')+1]).write_bytes(b'"probe"\n"1"\n')
                data={'status':'SUCCEEDED','artifact_status':'COMPLETED'}
            return SimpleNamespace(returncode=0,stdout=json.dumps({'ok':True,'data':data}).encode(),stderr=b'')
        with patch('harness.connectors.subprocess.run',side_effect=call):
            columns,rows,meta=thinkingdata_cli_query(self.s,run,{'THINKINGDATA_CLI_COMMAND':'fixture','THINKINGDATA_CLI_CONFIG':'ae.config.json'})
        self.assertEqual(columns,['probe']);self.assertEqual(rows,[['1']])
        self.assertEqual(meta['region'],'china');self.assertEqual(meta['host'],'https://china.example')
        self.assertTrue(all(c[c.index('--host')+1]=='https://china.example' for c in calls))

    def test_shared_cli_config_does_not_reuse_overseas_for_china(self):
        shared=self.root/'thinkingdata-cli'
        shared.mkdir()
        config=shared/'ae.config.json'
        config.write_text(json.dumps({'host':'https://overseas.example'}), encoding='utf-8')
        harness=self.root/'platform'
        self.assertEqual(cli_host(harness,{},'global'),'https://overseas.example')
        self.assertIsNone(cli_host(harness,{},'china'))
        config.write_text(json.dumps({'host':'https://overseas.example','chinaHost':'https://china.example'}), encoding='utf-8')
        self.assertEqual(cli_host(harness,{},'china'),'https://china.example')
        self.assertEqual(cli_host(harness,{'THINKINGDATA_CLI_HOST_CN':'https://custom.example'},'china'),'https://custom.example')
        self.assertEqual(cli_host(harness,{'THINKINGDATA_CLI_HOST_CN':'https://custom.example'},'global'),'https://overseas.example')

    def test_cli_double_bom_and_zone_are_preserved(self):
        run=dict(self.mapping,path='workspace/adhoc/runs/fixture',sql='SELECT 1 AS probe',provider_route={'zone_offset':9})
        def call(args,**kwargs):
            if args[1:3]==['auth','status']:data={'authenticated':True}
            elif args[1:3]==['capability','run']:data={'run_id':'remote-run','artifact_id':'artifact'}
            else:
                Path(args[args.index('--output')+1]).write_bytes(gzip.compress(b'\xef\xbb\xbf\xef\xbb\xbf"probe"\n"1"\n'))
                data={'status':'SUCCEEDED','artifact_status':'COMPLETED'}
            return SimpleNamespace(returncode=0,stdout=json.dumps({'ok':True,'data':data}).encode(),stderr=b'')
        with patch('harness.connectors.subprocess.run',side_effect=call):
            columns,rows,meta=thinkingdata_cli_query(self.s,run,{'THINKINGDATA_CLI_COMMAND':'fixture','THINKINGDATA_CLI_HOST':'https://example.com'})
        self.assertEqual(columns,['probe']);self.assertEqual(rows,[['1']]);self.assertEqual(meta['zone_offset'],9)
        request=json.loads(self.s.local(run['path']+'/cli/request.json').read_text(encoding='utf-8'))
        self.assertEqual((request['project_id'],request['zone_offset']),(24,9))

    def test_followup_region_change_is_not_pinned_to_previous_route(self):
        a=AI(self.s,self.q);self.q.ai=a
        prior=dict(id='prior',path='workspace/adhoc/runs/prior',question='demo 韩国收入',route=dict(self.mapping,category='payment'),state='completed')
        self.s.save('run',prior)
        with patch.object(a.retrieval,'projects',return_value=['demo']),patch('harness.ai.threading.Thread'):
            started=a.auto_query({'question':'改为台湾收入','current_run_id':'prior'})
        self.assertEqual(started['route']['version'],'tw')
        self.assertNotEqual(started['route']['project'],'24')

if __name__=='__main__':unittest.main()
