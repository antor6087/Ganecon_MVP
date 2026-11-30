from pathlib import Path
import sys,tempfile,unittest,json,sqlite3,threading,urllib.request,urllib.error,time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,Problem,ROOT,CONTRACT,duration_hours,timestamp,parse_csv,calculate,csv_export
from mapping_model import canonical,fingerprint,fit,Mapper
from train_model import corpus
from app import make_handler
from http.server import ThreadingHTTPServer

ASSET_MAP={'Machine Tag':'equipment_id','Asset Name':'equipment_description','Equipment Type':'asset_type','Manufacturer':'manufacturer','Operating Hours':'operating_hours','Failure Count':'failure_count'}
WO_MAP={'Ticket Number':'work_order_id','Machine Tag':'equipment_id','Work Type':'maintenance_type','Completion Status':'status','Reported Date':'start_date','Actual Finish':'completion_date','Outage Duration':'downtime_hours','Total Cost':'cost_total','Work Description':'description'}

def review(store,kind,text,name='fixture.csv',mapping=None,policy=None):
 p=store.preview(kind,name,text);targets=mapping or(ASSET_MAP if kind=='assets'else WO_MAP)
 decisions=[{'source':h,'target':targets.get(h),'approved':True,'unit':'embedded'}for h in p['headers']]
 return store.validate({'preview_id':p['id'],'mapping':decisions,'reviewer':'Synthetic test reviewer','policy':policy or{'currency':'AUD','time_origin':'reported'}})

class CoreCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-mvp-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def sample(self,name):return(ROOT/'samples'/name).read_text(encoding='utf-8')
 def seed_assets(self):
  v=review(self.store,'assets',self.sample('assets.csv'));return self.store.commit(v['validation_id'],True,True)
 def test_canonical_contract_exact_fields_and_dataset_scope(self):
  self.assertEqual(len(CONTRACT['datasets']['work-orders']['columns']),18);self.assertEqual(len(CONTRACT['datasets']['assets']['columns']),14)
  p=self.store.preview('work-orders','a.csv','wonum\nW1\n')
  with self.assertRaises(Problem)as e:self.store.validate({'preview_id':p['id'],'reviewer':'QA','mapping':[{'source':'wonum','target':'wonum','approved':True}]})
  self.assertTrue(any('canonical'in d for d in e.exception.details))
 def test_explicit_minutes_120_is_two_hours(self):self.assertEqual(duration_hours('120min')[0],2)
 def test_hours_minutes_seconds_equivalent(self):
  for value in ['2h','120 MIN','7200seconds']:
   with self.subTest(value=value):self.assertEqual(duration_hours(value)[0],2)
 def test_bare_duration_requires_decision(self):
  with self.assertRaises(ValueError):duration_hours('120')
  self.assertEqual(duration_hours('120','min')[0],2)
 def test_unknown_negative_nonfinite_and_comma_units_refused(self):
  for value in ['120ticks','-2h','NaNh','infh','1,200min','two hours','1e3h']:
   with self.subTest(value=value),self.assertRaises(ValueError):duration_hours(value)
 def test_declared_unit_cannot_silently_override_embedded_unit(self):
  with self.assertRaises(ValueError):duration_hours('120min','h')
 def test_timestamp_timezone_conversion(self):self.assertEqual(timestamp('2026-01-05T18:00:00+08:00'),'2026-01-05T10:00:00Z')
 def test_ambiguous_or_invalid_dates_refused(self):
  for value in ['03/04/2026','2026-02-30T00:00:00Z','2026-01-01T10:00:00','2026-01-01']:
   with self.subTest(value=value),self.assertRaises(ValueError):timestamp(value)
 def test_csv_bom_quoted_comma_newline_and_blank_ledger(self):
  headers,rows=parse_csv('\ufeffid,description\r\nW1,"pump, bearing\nreplaced"\r\n\r\n')
  self.assertEqual(headers,['id','description']);self.assertEqual(rows[0]['values'][1],'pump, bearing\nreplaced');self.assertTrue(rows[1]['blank'])
 def test_csv_duplicate_headers_and_bad_width_refused(self):
  for value in ['ID,id\n1,2','id,name\n1,2,3','id,\n1,2','id\n"unclosed']:
   with self.subTest(value=value),self.assertRaises(Problem):parse_csv(value)
 def test_csv_limits(self):
  with self.assertRaises(Problem):parse_csv('id\n'+'a'*15001)
  with self.assertRaises(Problem):parse_csv(','.join('f'+str(i)for i in range(65))+'\n'+','.join('x'for _ in range(65)))
 def test_unreviewed_mapping_refused(self):
  p=self.store.preview('assets','a','tag\nA\n')
  with self.assertRaises(Problem):self.store.validate({'preview_id':p['id'],'reviewer':'QA','mapping':[{'source':'tag','target':'equipment_id','approved':False}]})
 def test_ignored_column_also_requires_review(self):
  p=self.store.preview('assets','a','tag,notes\nA,private\n')
  with self.assertRaises(Problem):self.store.validate({'preview_id':p['id'],'reviewer':'QA','mapping':[{'source':'tag','target':'equipment_id','approved':True},{'source':'notes','target':None,'approved':False}]})
 def test_mapping_collision_refused(self):
  with self.assertRaises(Problem):review(self.store,'assets','tag,id\nA,A\n',mapping={'tag':'equipment_id','id':'equipment_id'})
 def test_missing_required_mapping_refused(self):
  with self.assertRaises(Problem):review(self.store,'assets','note\nA\n',mapping={'note':'equipment_description'})
 def test_date_meaning_must_be_reviewed(self):
  with self.assertRaises(Problem):review(self.store,'work-orders',self.sample('maintenance.csv'),policy={'currency':'AUD'})
 def test_cost_currency_must_be_reviewed(self):
  with self.assertRaises(Problem):review(self.store,'work-orders',self.sample('maintenance.csv'),policy={'time_origin':'reported'})
 def test_asset_link_validation(self):
  self.seed_assets();v=review(self.store,'work-orders',self.sample('quality-challenge.csv'))
  self.assertTrue(any(i['field']=='equipment_id'and i['severity']=='error'for i in v['issues']))
 def test_quality_challenge_known_ledger_and_arithmetic(self):
  self.seed_assets();v=review(self.store,'work-orders',self.sample('quality-challenge.csv'))
  self.assertEqual(v['ledger'],{'accepted':3,'rejected':4,'duplicate':1,'blank':0,'parsed':8});self.assertEqual(v['analytics']['mean_restore_hours'],4)
  self.assertEqual([i['record']for i in v['rows']if i['status']=='rejected'],[4,5,6,7])
 def test_dry_run_writes_no_operational_records_or_events(self):
  review(self.store,'assets',self.sample('assets.csv'));self.assertEqual(self.store.history()['counts'],{})
  with self.store.connect()as db:self.assertEqual(db.execute('SELECT count(*) FROM events').fetchone()[0],0)
 def test_commit_requires_explicit_confirmation(self):
  v=review(self.store,'assets',self.sample('assets.csv'))
  with self.assertRaises(Problem):self.store.commit(v['validation_id'],True,False)
 def test_partial_import_requires_warning_acknowledgement(self):
  self.seed_assets();v=review(self.store,'work-orders',self.sample('quality-challenge.csv'))
  with self.assertRaises(Problem):self.store.commit(v['validation_id'],False,True)
  r=self.store.commit(v['validation_id'],True,True);self.assertEqual(self.store.history()['counts']['work-orders'],3);self.assertEqual(r['ledger']['rejected'],4)
 def test_repeat_commit_is_idempotent(self):
  v=review(self.store,'assets',self.sample('assets.csv'));a=self.store.commit(v['validation_id'],True,True);b=self.store.commit(v['validation_id'],True,True)
  self.assertEqual(a['upload_id'],b['upload_id']);self.assertTrue(b['replayed']);self.assertEqual(self.store.history()['counts']['assets'],3)
 def test_duplicate_reupload_inserts_nothing(self):
  self.seed_assets();v=review(self.store,'assets',self.sample('assets.csv'));self.assertEqual(v['ledger']['duplicate'],3)
  with self.assertRaises(Problem):self.store.commit(v['validation_id'],True,True)
 def test_conflicting_duplicate_group_rejects_both(self):
  v=review(self.store,'assets','Machine Tag,Asset Name\nA,First\nA,Second\n');self.assertEqual(v['ledger']['rejected'],2)
 def test_conflicting_existing_record_not_overwritten(self):
  self.seed_assets();v=review(self.store,'assets','Machine Tag,Asset Name\nP-101,Changed\n');self.assertEqual(v['ledger']['rejected'],1)
 def test_new_asset_dataset_makes_old_validation_stale(self):
  w=review(self.store,'work-orders',self.sample('maintenance.csv'));self.seed_assets()
  with self.assertRaises(Problem)as e:self.store.commit(w['validation_id'],True,True)
  self.assertEqual(e.exception.status,409)
 def test_concurrent_commit_has_one_import(self):
  v=review(self.store,'assets',self.sample('assets.csv'))
  with ThreadPoolExecutor(max_workers=2)as pool:results=list(pool.map(lambda _:self.store.commit(v['validation_id'],True,True),range(2)))
  self.assertEqual(results[0]['upload_id'],results[1]['upload_id']);self.assertEqual(len(self.store.history()['runs']),1)
 def test_fault_rolls_back_data_registry_and_event(self):
  v=review(self.store,'assets',self.sample('assets.csv'))
  def fail(_):raise RuntimeError('Injected post-records failure')
  self.store.fault_hook=fail
  with self.assertRaises(RuntimeError):self.store.commit(v['validation_id'],True,True)
  self.assertEqual(self.store.history()['counts'],{});self.assertEqual(self.store.history()['runs'],[])
  with self.store.connect()as db:self.assertEqual(db.execute('SELECT count(*) FROM events').fetchone()[0],0)
  self.store.fault_hook=None;self.assertEqual(self.store.commit(v['validation_id'],True,True)['ledger']['accepted'],3)
 def test_complete_workflow_independent_known_answer(self):
  assets=self.seed_assets();v=review(self.store,'work-orders',self.sample('maintenance.csv'));r=self.store.commit(v['validation_id'],True,True)
  self.assertEqual(r['analytics']['mean_restore_hours'],4);self.assertEqual(r['analytics']['qualifying_records'],3);self.assertEqual(r['analytics']['downtime_hours_total'],13);self.assertEqual(r['analytics']['cost_total'],1900)
  self.assertEqual(r['analytics']['excluded'],{'not_corrective':1,'not_completed':1});self.assertIn(assets['upload_id'],r['provenance']['asset_dataset_upload_ids'])
  self.assertEqual(r['rows'][0]['data']['downtime_hours'],2);self.assertEqual(r['rows'][0]['raw']['Outage Duration'],'120min')
 def test_actual_start_is_not_mislabelled_restore_mttr(self):
  v=review(self.store,'work-orders',self.sample('maintenance.csv'),policy={'currency':'AUD','time_origin':'actual_start'})
  self.assertIsNone(v['analytics']['mean_restore_hours']);self.assertEqual(v['analytics']['mean_repair_hours'],4)
 def test_missing_values_not_reported_as_zero(self):
  a=calculate([{'work_order_id':'W','maintenance_type':'PM'}],'work-orders',{});self.assertIsNone(a['cost_total']);self.assertIsNone(a['downtime_hours_total']);self.assertIsNone(a['mean_restore_hours'])
 def test_nonpositive_and_missing_metric_intervals_accounted(self):
  a=calculate([{'maintenance_type':'CM','status':'COMPLETED','start_date':'2026-01-01T10:00:00Z','completion_date':'2026-01-01T10:00:00Z'},{'maintenance_type':'RM','status':'COMPLETED'}],'work-orders',{'time_origin':'reported'})
  self.assertEqual(a['excluded'],{'non_positive_interval':1,'missing_dates':1});self.assertIsNone(a['mean_restore_hours'])
 def test_microsecond_and_offset_date_ordering(self):
  text='Ticket Number,Reported Date,Actual Finish\nX,2026-01-01T10:00:00Z,2026-01-01T10:00:00.100000Z\n'
  v=review(self.store,'work-orders',text);self.assertEqual(v['ledger']['accepted'],1)
 def test_provenance_and_raw_values_survive_restart(self):
  self.seed_assets();v=review(self.store,'work-orders',self.sample('maintenance.csv'));r=self.store.commit(v['validation_id'],True,True);restored=Store(self.temp.name).result(r['upload_id'])
  self.assertEqual(r,restored)
  for key in ['dataset_version','content_sha256','mapping_version','unit_rule_version','calculation_version','model_version','model_sha256','source_contract_sha256','dataset_fingerprint','reviewer']:self.assertTrue(restored['provenance'][key])
 def test_mapping_or_unit_change_changes_lineage(self):
  p=self.store.preview('assets','a','Machine Tag,Operating Hours\nA,120\n');base={'preview_id':p['id'],'reviewer':'QA','policy':{},'mapping':[{'source':'Machine Tag','target':'equipment_id','approved':True},{'source':'Operating Hours','target':'operating_hours','unit':'min','approved':True}]}
  a=self.store.validate(base);base['mapping'][1]['unit']='h';b=self.store.validate(base)
  self.assertNotEqual(a['provenance']['mapping_version'],b['provenance']['mapping_version']);self.assertEqual(a['rows'][0]['data']['operating_hours'],2);self.assertEqual(b['rows'][0]['data']['operating_hours'],120)
 def test_expired_validation_refused(self):
  v=review(self.store,'assets',self.sample('assets.csv'))
  with self.store.connect()as db:db.execute('UPDATE validations SET created=? WHERE id=?',(time.time()-1000,v['validation_id']))
  with self.assertRaises(Problem)as e:self.store.commit(v['validation_id'],True,True)
  self.assertEqual(e.exception.status,410)
 def test_csv_export_prevents_formula_interpretation(self):
  text=csv_export([{'value':'=HYPERLINK("http://evil")'},{'value':'@SUM(1)'},{'value':3.5}],['value'])
  self.assertIn("'=HYPERLINK",text);self.assertIn("'@SUM",text);self.assertIn('3.5',text)
 def test_model_training_and_heldout_splits_disjoint(self):
  rows=corpus()
  for dataset in CONTRACT['datasets']:
   train={canonical(r['header'])for r in rows if r['dataset']==dataset and r['split']=='train'};held={canonical(r['header'])for r in rows if r['dataset']==dataset and r['split']=='test'};self.assertFalse(train&held)
 def test_model_bound_to_current_contract(self):self.assertEqual(self.store.mapper.document['contract_sha256'],fingerprint(CONTRACT))
 def test_canonical_text_length_limit_enforced(self):
  v=review(self.store,'assets','Machine Tag,Asset Name\nA,'+'x'*501+'\n');self.assertEqual(v['ledger']['rejected'],1)
 def test_legacy_header_suggestions_emit_canonical_targets(self):
  self.assertEqual(self.store.mapper.suggest('work-orders','wonum')['target'],'work_order_id')
  self.assertEqual(self.store.mapper.suggest('work-orders','assetnum')['target'],'equipment_id')
 def test_model_retraining_is_reproducible(self):
  rows=corpus();doc=json.loads((ROOT/'model.json').read_text())
  for dataset in CONTRACT['datasets']:
   self.assertEqual(fingerprint(fit([r for r in rows if r['dataset']==dataset and r['split']=='train'])),fingerprint(doc['datasets'][dataset]['model']))
 def test_model_outputs_only_canonical_targets(self):
  for dataset,d in CONTRACT['datasets'].items():
   allowed={f['key']for f in d['columns']}
   for row in corpus():
    if row['dataset']==dataset:self.assertIn(self.store.mapper.suggest(dataset,row['header'])['target'],allowed|{None})
 def test_ambiguous_header_requires_manual_review(self):
  for dataset in CONTRACT['datasets']:
   for header in ['number','date','value','notes']:self.assertIsNone(self.store.mapper.suggest(dataset,header)['target'])

class HttpCase(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory(prefix='ganecon-http-test-');cls.store=Store(cls.temp.name);cls.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(cls.store));cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.url='http://127.0.0.1:'+str(cls.server.server_port)
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.temp.cleanup()
 def request(self,path,body=None,headers=None):
  h={'Content-Type':'application/json','X-Prototype-Request':'1'};h.update(headers or{})
  req=urllib.request.Request(self.url+path,data=json.dumps(body).encode()if body is not None else None,headers=h)
  try:r=urllib.request.urlopen(req,timeout=10)
  except urllib.error.HTTPError as e:r=e
  return r.status,r.headers,r.read()
 def test_http_preview_validate_commit_full_path(self):
  s,h,b=self.request('/api/preview',{'kind':'assets','filename':'a.csv','text':'Machine Tag\nHTTP-A\n'});self.assertEqual(s,200);p=json.loads(b)
  s,h,b=self.request('/api/validate',{'preview_id':p['id'],'reviewer':'HTTP QA','policy':{},'mapping':[{'source':'Machine Tag','target':'equipment_id','approved':True}]});self.assertEqual(s,200);v=json.loads(b)
  s,h,b=self.request('/api/commit',{'validation_id':v['validation_id'],'confirm':True,'accept_warnings':True});self.assertEqual(s,200);r=json.loads(b)
  s,h,b=self.request('/api/results/'+r['upload_id']+'.csv');self.assertEqual(s,200);self.assertIn(b'HTTP-A',b)
 def test_cross_origin_write_refused(self):self.assertEqual(self.request('/api/preview',{},headers={'Origin':'https://untrusted.example'})[0],403)
 def test_missing_custom_header_refused(self):self.assertEqual(self.request('/api/preview',{},headers={'X-Prototype-Request':''})[0],403)
 def test_host_header_refused(self):self.assertEqual(self.request('/api/meta',headers={'Host':'untrusted.example'})[0],403)
 def test_database_and_traversal_not_served(self):
  for path in ['/data/workspace.sqlite3','/../core.py','/static/../app.py']:
   with self.subTest(path=path):self.assertEqual(self.request(path)[0],404)
 def test_security_headers_and_model_meta(self):
  status,headers,body=self.request('/api/meta');self.assertEqual(status,200);self.assertEqual(headers['X-Content-Type-Options'],'nosniff');self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy']);self.assertEqual(json.loads(body)['model']['algorithm'],'Character TF-IDF nearest centroid')
 def test_invalid_json_shape_refused(self):self.assertEqual(self.request('/api/validate',[])[0],400)

if __name__=='__main__':unittest.main(verbosity=2)
