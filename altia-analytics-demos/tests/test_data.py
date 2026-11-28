import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from liquidity_demo.config import DemoError,read_env,settings,identifier
from liquidity_demo.snapshot import make_snapshot,read_snapshot,write_snapshot,compare,decimal_text
from liquidity_demo.providers import extract,sync,ddl
from liquidity_demo.powerbi import materialize

ROOT=Path(__file__).resolve().parents[1]
STAMP='2026-11-01T12:34:56.123456789'

def fixture():
    return [{'day_number':1,'hqla':'125.0000000000','total_net_cash_outflows':'100.00','lcr':'1.250000000000','source_timestamp':STAMP},
            {'day_number':2,'hqla':'110.0000000000','total_net_cash_outflows':'100.00','lcr':'1.100000000000','source_timestamp':STAMP}]

class ConfigTests(unittest.TestCase):
    def test_literal_env_cannot_execute_or_expand(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.env';p.write_text('VALUE="$(Get-Content secrets)"\nPASSWORD="a#b=c"\n',encoding='utf-8')
            self.assertEqual(read_env(p),{'VALUE':'$(Get-Content secrets)','PASSWORD':'a#b=c'})
    def test_reject_duplicate_and_bad_syntax(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.env'
            for text in ['A=1\nA=2','export A=1','A="broken']:
                p.write_text(text)
                with self.assertRaises(DemoError):read_env(p)
    def test_only_root_env_is_used(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'config').mkdir();(p/'.env').write_text('DEMO_HORIZON=10')
            (p/'config/demo.snowflake.env').write_text('DEMO_HORIZON=20')
            with patch.dict(os.environ,{'DEMO_HORIZON':'30','SNOWFLAKE_TOKEN':'process-only'},clear=True):
                self.assertEqual(settings(p),{'DEMO_HORIZON':'10'})
    def test_identifiers_block_sql_injection(self):
        for name in ['a;DROP TABLE x','a.b',"x'",'x--','1x','']:
            with self.assertRaises(DemoError):identifier(name)
    def test_missing_root_env_fails_even_with_legacy_config(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'config').mkdir()
            (p/'config/demo.snowflake.env').write_text('DEMO_HORIZON=20')
            with self.assertRaisesRegex(DemoError,'Falta .env'):settings(p)

    def test_doctor_uses_repo_root_from_another_directory(self):
        from liquidity_demo.cli import main
        output=io.StringIO()
        with tempfile.TemporaryDirectory() as td, patch('liquidity_demo.cli.settings',return_value={'SNOWFLAKE_USER':'private-user','FABRIC_CLIENT_SECRET':'private-secret'}) as loader:
            previous=Path.cwd()
            try:
                os.chdir(td)
                with patch('sys.stdout',output):
                    self.assertEqual(main(['doctor','--provider','snowflake']),0)
            finally:os.chdir(previous)
        loader.assert_called_once_with(ROOT)
        result=json.loads(output.getvalue())
        self.assertEqual(result['config_file'],str(ROOT/'.env'))
        self.assertEqual(result['configured_keys'],['SNOWFLAKE_USER'])
        self.assertNotIn('private-',output.getvalue())

    def test_public_config_excludes_credentials_and_unknown_vite_keys(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('public_config',ROOT/'scripts/public_config.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        expected={'FABRIC_WORKSPACE_NAME':'demo','FABRIC_WORKSPACE_ID':'workspace','FABRIC_SEMANTIC_MODEL_ID':'model','VITE_RAYFIN_API_URL':'https://example.invalid','VITE_RAYFIN_PUBLISHABLE_KEY':'public'}
        cfg={**expected,'SNOWFLAKE_PASSWORD':'private','FABRIC_CLIENT_SECRET':'private','VITE_UNEXPECTED_SECRET':'private'}
        self.assertEqual(module.public_config(cfg),expected)

class SnapshotTests(unittest.TestCase):
    def test_known_values_and_nanosecond_timestamp(self):
        m,r=make_snapshot(fixture(),2,'D.P.LCR',origin='unit_fixture')
        self.assertEqual(m['minimum_lcr'],'1.100000000000');self.assertEqual(m['source_timestamp'],STAMP)
        self.assertEqual(len(m['run_id']),27)
    def test_order_independent_and_changes_detected(self):
        a,_=make_snapshot(fixture(),2,'D.P.LCR');b,_=make_snapshot(list(reversed(fixture())),2,'D.P.LCR')
        self.assertEqual(a['run_id'],b['run_id'])
        values=fixture();values[0]['hqla']='126';values[0]['lcr']='1.26'
        c,_=make_snapshot(values,2,'D.P.LCR');self.assertNotEqual(a['run_id'],c['run_id'])
    def test_no_timestamp_timezone_invention(self):
        for stamp in ['2026-11-01T12:34:56.123456Z',STAMP+'Z','2026-02-30T12:34:56.123456789']:
            raw=fixture();raw[0]['source_timestamp']=stamp
            with self.assertRaises(DemoError):make_snapshot(raw,2,'D.P.LCR')
    def test_duplicate_missing_mixed_runs(self):
        cases=[fixture()[:1],fixture()+fixture()[:1],fixture()]
        cases[-1][0]['source_timestamp']='2026-11-02T12:34:56.123456789'
        for case in cases:
            with self.assertRaises(DemoError):make_snapshot(case,2,'D.P.LCR')
    def test_invalid_financial_data_rejected(self):
        for field,value in [('hqla','-1'),('lcr','NaN'),('lcr','0'),('total_net_cash_outflows','0'),('day_number',1.5)]:
            raw=fixture();raw[0][field]=value
            with self.assertRaises(DemoError):make_snapshot(raw,2,'D.P.LCR')
    def test_precision_is_not_silently_rounded(self):
        self.assertEqual(decimal_text('12345678901234567890.1234567890',10),'12345678901234567890.1234567890')
        with self.assertRaises(DemoError):decimal_text('1.12345678901',10)
    def test_source_division_rounding_preserves_stored_lcr(self):
        raw=fixture()[:1]
        raw[0].update(hqla='1.00',total_net_cash_outflows='3.00',lcr='0.333333330000')
        manifest,rows=make_snapshot(raw,1,'D.P.LCR')
        self.assertEqual(rows[0]['lcr'],'0.333333330000')
        altered=copy.deepcopy(rows);altered[0]['lcr']='0.333333333333'
        with self.assertRaises(DemoError):compare(manifest,rows,altered)
    def test_source_rounding_does_not_accept_nearby_wrong_ratios(self):
        for lcr in ['0.333333330001','0.333333340000']:
            raw=fixture()[:1]
            raw[0].update(hqla='1.00',total_net_cash_outflows='3.00',lcr=lcr)
            with self.assertRaises(DemoError):make_snapshot(raw,1,'D.P.LCR')
    def test_source_rounding_half_up_and_cent_scale_guard(self):
        raw=fixture()[:1]
        raw[0].update(hqla='0.01',total_net_cash_outflows='2000000.00',lcr='0.000000010000')
        self.assertEqual(make_snapshot(raw,1,'D.P.LCR')[1][0]['lcr'],'0.000000010000')
        raw[0].update(hqla='1.001',total_net_cash_outflows='3.00',lcr='0.333666670000')
        with self.assertRaises(DemoError):make_snapshot(raw,1,'D.P.LCR')
    def test_snapshot_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'snapshot';m,r=make_snapshot(fixture(),2,'D.P.LCR',origin='unit_fixture');write_snapshot(p,m,r)
            self.assertEqual(read_snapshot(p),(m,r))
            data=(p/'snapshot.csv').read_text().replace('125.000','126.000');(p/'snapshot.csv').write_text(data)
            with self.assertRaises(DemoError):read_snapshot(p)
    def test_manifest_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'snapshot';m,r=make_snapshot(fixture(),2,'D.P.LCR');write_snapshot(p,m,r)
            m['row_count']=99;(p/'manifest.json').write_text(json.dumps(m))
            with self.assertRaises(DemoError):read_snapshot(p)
    def test_existing_snapshot_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'snapshot';m,r=make_snapshot(fixture(),2,'D.P.LCR');write_snapshot(p,m,r);write_snapshot(p,m,r)
            other=dict(m,source_query_id='different')
            with self.assertRaises(DemoError):write_snapshot(p,other,r)
    def test_replica_exact_decimals_and_drift(self):
        m,r=make_snapshot(fixture(),2,'D.P.LCR')
        self.assertTrue(compare(m,r,list(reversed(r)))['matches'])
        broken=copy.deepcopy(r);broken[1]['hqla']='111';broken[1]['lcr']='1.11'
        with self.assertRaises(DemoError):compare(m,r,broken)

class AdapterTests(unittest.TestCase):
    def test_ddl_without_result_set_does_not_fetch_rows(self):
        from unittest.mock import Mock
        from liquidity_demo.providers import query
        conn=Mock();cursor=conn.cursor.return_value
        cursor.description=None;cursor.sfqid=None
        cursor.fetchall.side_effect=AssertionError('DDL has no result set')
        self.assertEqual(query(conn,'CREATE TABLE demo (id INT)'),([],None))
        cursor.close.assert_called_once()
    @patch('liquidity_demo.providers.query')
    def test_extract_pins_timestamp_as_parameter(self,q):
        q.return_value=([],None);extract(object(),{},30,STAMP)
        sql,params=q.call_args.args[1:]
        self.assertNotIn(STAMP,sql);self.assertIn('TO_TIMESTAMP_NTZ(%s)',sql)
        self.assertEqual(params,(STAMP,30))
    @patch('liquidity_demo.providers.query')
    def test_latest_is_single_statement(self,q):
        q.return_value=([],None);extract(object(),{},30)
        self.assertEqual(q.call_count,1);self.assertIn('MAX(CREATED_TIMESTAMP)',q.call_args.args[1])
    def test_no_snowflake_write_adapter(self):
        with self.assertRaises(DemoError):ddl('snowflake',{})
    def test_no_publish_test_fixture(self):
        m,r=make_snapshot(fixture(),2,'fixture',origin='unit_fixture')
        with self.assertRaises(DemoError):sync(object(),'fabric',{},m,r)
    @patch('liquidity_demo.providers.query')
    @patch('liquidity_demo.providers.read_replica')
    def test_existing_run_is_checked_before_inserting(self,read,q):
        from unittest.mock import Mock
        m,r=make_snapshot(fixture(),2,'D.P.LCR');read.return_value=r
        self.assertEqual(sync(Mock(),'fabric',{},m,r)['status'],'already_present')
        self.assertFalse(any('INSERT INTO' in call.args[1] for call in q.call_args_list))
    @patch('liquidity_demo.providers.query')
    @patch('liquidity_demo.providers.read_replica')
    def test_partial_run_refuses_repair(self,read,q):
        from unittest.mock import Mock
        m,r=make_snapshot(fixture(),2,'D.P.LCR');read.return_value=r[:1]
        with self.assertRaises(DemoError):sync(Mock(),'fabric',{},m,r)
        self.assertFalse(any('INSERT INTO' in call.args[1] for call in q.call_args_list))
    @patch('liquidity_demo.providers.query')
    @patch('liquidity_demo.providers.read_replica')
    def test_load_uses_one_parameterized_insert(self,read,q):
        from unittest.mock import Mock
        m,r=make_snapshot(fixture(),2,'D.P.LCR');read.side_effect=[[],r];conn=Mock()
        sync(conn,'fabric',{},m,r)
        calls=[c for c in q.call_args_list if 'INSERT INTO' in c.args[1]]
        self.assertEqual(len(calls),1);self.assertEqual(calls[0].args[1].count('?'),14)
        self.assertNotIn(m['run_id'],calls[0].args[1]);self.assertEqual(conn.commit.call_count,2)
    def test_powerbi_config_has_no_credentials(self):
        m,r=make_snapshot(fixture(),2,'LIQUIDITY_RISK_DB.PRESENTATION.LCR')
        cfg={'SNOWFLAKE_SERVER':'test.snowflakecomputing.com','SNOWFLAKE_WAREHOUSE':'WH','SNOWFLAKE_ROLE':'ROLE','SNOWFLAKE_PASSWORD':'secret-never-export'}
        with tempfile.TemporaryDirectory() as td:
            materialize(ROOT,cfg,m,r,td)
            text=''.join(p.read_text() for p in Path(td).iterdir())
            self.assertNotIn('secret-never-export',text)
            expected=json.loads((Path(td)/'expected-metrics.json').read_text())
            self.assertEqual(expected['days_below_target'],1)
            self.assertIn(STAMP,text)
            import hashlib
            context=json.loads((Path(td)/'demo-context.json').read_text())
            self.assertEqual(context['lcrSha256'],hashlib.sha256(b'1|1.250000000000\n2|1.100000000000\n').hexdigest())
    @patch('liquidity_demo.providers.query')
    @patch('liquidity_demo.providers.read_replica')
    def test_failed_readback_rolls_back_fabric_insert(self,read,q):
        from unittest.mock import Mock
        m,r=make_snapshot(fixture(),2,'D.P.LCR');read.side_effect=[[],r[:1]];conn=Mock()
        with self.assertRaises(DemoError):sync(conn,'fabric',{},m,r)
        conn.rollback.assert_called_once();self.assertEqual(conn.commit.call_count,1)
    @patch('liquidity_demo.providers.query')
    @patch('liquidity_demo.providers.read_replica')
    def test_delta_load_does_not_require_dbapi_commit(self,read,q):
        from unittest.mock import Mock
        m,r=make_snapshot(fixture(),2,'D.P.LCR');read.side_effect=[[],r];conn=Mock()
        self.assertEqual(sync(conn,'databricks',{'DATABRICKS_CATALOG':'demo','DATABRICKS_SCHEMA':'liquidity'},m,r)['status'],'loaded')
        conn.commit.assert_not_called();conn.rollback.assert_not_called()

if __name__=='__main__':unittest.main()
