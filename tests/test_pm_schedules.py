"""PM schedules dataset (prototype fields from a client export layout). Synthetic fixtures only."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,Problem,CONTRACT
from test_mvp import review

HEAD='pm_task_id,job_plan_id,equipment_id,Frequency,frequency_unit,frequency_per Year,estimated_hours,assigned_craft,cost_per_execution,labor_cost,parts_cost,service_cost\n'
MAP={'pm_task_id':'pm_task_id','job_plan_id':'job_plan_id','equipment_id':'equipment_id','Frequency':'frequency','frequency_unit':'frequency_unit','estimated_hours':'estimated_hours','assigned_craft':'assigned_craft','cost_per_execution':'cost_per_execution','labor_cost':'labor_cost','parts_cost':'parts_cost','service_cost':'service_cost'}
POLICY={'currency':'AUD','cost_format':'grouped'}

def check(store,text,mapping=MAP,policy=POLICY):
 p=store.preview('pm-schedules','pm.csv',text)
 return store.validate({'preview_id':p['id'],'reviewer':'QA','policy':policy,'mapping':[{'source':h,'target':mapping.get(h),'approved':True,'unit':'h'}for h in p['headers']]})

class PmCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-pm-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()

 def test_frequency_comes_from_interval_and_unit_not_supplied_per_year(self):
  v=check(self.store,HEAD+'P1,J1,E1,26,WEEKS,1,2,CIVIL,"$100.00","$60.00","$40.00",\nP2,J1,E1,3,months,4,1,ELEC,,"$10.00",,"$5.00"\n')
  self.assertEqual(v['ledger']['accepted'],2);a,b=v['rows'][0]['data'],v['rows'][1]['data']
  self.assertAlmostEqual(a['executions_per_year'],365.25/7/26);self.assertEqual(b['frequency_unit'],'MONTHS');self.assertEqual(b['executions_per_year'],4)
  self.assertEqual(b['cost_per_execution'],15)
  an=v['analytics'];self.assertAlmostEqual(an['planned_hours_per_year'],2*365.25/7/26+4);self.assertAlmostEqual(an['planned_cost_per_year'],100*365.25/7/26+60)
 def test_same_pm_with_two_job_plans_is_two_records(self):
  v=check(self.store,HEAD+'P1,J1,E1,26,WEEKS,,,,,,,\nP1,J2,E1,26,WEEKS,,,,,,,\nP1,J2,E1,26,WEEKS,,,,,,,\n')
  self.assertEqual((v['ledger']['accepted'],v['ledger']['duplicate']),(2,1))
 def test_per_year_column_cannot_be_mapped(self):
  with self.assertRaises(Problem)as e:check(self.store,HEAD+'P1,J1,E1,26,WEEKS,1,,,,,,\n',mapping=MAP|{'frequency_per Year':'executions_per_year'})
  self.assertTrue(any('calculated'in d for d in e.exception.details))
  self.assertTrue(CONTRACT['datasets']['pm-schedules']['columns'][7]['derived'])
 def test_bad_frequency_rejected(self):
  v=check(self.store,HEAD+'P1,J1,E1,0,WEEKS,,,,,,,\nP2,J1,E1,26,fortnights,,,,,,,\nP3,J1,E1,,WEEKS,,,,,,,\n');self.assertEqual(v['ledger']['rejected'],3)
 def test_cost_mismatch_warns(self):
  v=check(self.store,HEAD+'P1,J1,E1,26,WEEKS,,,,"$100.00","$10.00",,\n');self.assertTrue(any(i['field']=='cost_per_execution'and i['severity']=='warning'for i in v['issues']))
 def test_links_to_assets_and_job_plans(self):
  a=review(self.store,'assets','Machine Tag\nE1\n');self.store.commit(a['validation_id'],True,True)
  j=review(self.store,'job-plans','JP num,Task\nJ1,10\n',mapping={'JP num':'job_plan_id','Task':'task_sequence'},policy={});self.store.commit(j['validation_id'],True,True)
  v=check(self.store,HEAD+'P1,J1,E1,26,WEEKS,,,,,,,\nP2,J9,E9,26,WEEKS,,,,,,,\n')
  self.assertEqual({(i['record'],i['field'])for i in v['issues']if i['severity']=='warning'},{(3,'equipment_id'),(3,'job_plan_id')})
  r=self.store.commit(v['validation_id'],True,True);pm=r['link_check']['pm_schedules']
  self.assertEqual((pm['schedules'],pm['equipment_missing_count'],pm['job_plan_missing_count']),(2,1,1))
 def test_model_suggests_export_columns(self):
  p=self.store.preview('pm-schedules','pm.csv',HEAD+'P1,J1,E1,26,WEEKS,1,,,,,,\n')
  got={s['source']:s['target']for s in p['suggestions']};self.assertEqual({k:got[k]for k in MAP},MAP);self.assertIsNone(got['frequency_per Year'])

if __name__=='__main__':unittest.main(verbosity=2)
