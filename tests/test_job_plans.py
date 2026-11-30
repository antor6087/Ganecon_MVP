"""Job plans dataset (prototype fields from a client export layout). Synthetic fixtures only."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,CONTRACT,record_key
from test_mvp import review

MAP={'JP num':'job_plan_id','Task':'task_sequence','Description':'task_description'}
TEXT='JP num,Task,Description\n900,10,Safety - log into site\n900,20,"Inspect lids, doors and gates"\n901,10,Check pump\n'

class JobPlanCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-jp-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()

 def test_contract_marks_prototype_origin_and_composite_key(self):
  d=CONTRACT['datasets']['job-plans'];self.assertEqual(d['origin'],'prototype');self.assertEqual(d['key_fields'],['job_plan_id','task_sequence'])
  self.assertEqual(record_key('job-plans',{'job_plan_id':'900','task_sequence':10}),'900|10');self.assertIsNone(record_key('job-plans',{'job_plan_id':'900','task_sequence':None}))
 def test_tasks_import_with_composite_key(self):
  v=review(self.store,'job-plans',TEXT,mapping=MAP,policy={})
  self.assertEqual(v['ledger'],{'accepted':3,'rejected':0,'duplicate':0,'blank':0,'parsed':3})
  self.assertEqual((v['analytics']['job_plans'],v['analytics']['tasks']),(2,3))
  r=self.store.commit(v['validation_id'],True,True)
  with self.store.connect()as db:keys=[x[0]for x in db.execute("SELECT natural_key FROM records WHERE kind='job-plans' ORDER BY natural_key")]
  self.assertEqual(keys,['900|10','900|20','901|10'])
 def test_reimport_is_duplicate_and_changed_task_goes_to_review(self):
  v=review(self.store,'job-plans',TEXT,mapping=MAP,policy={});self.store.commit(v['validation_id'],True,True)
  self.assertEqual(review(self.store,'job-plans',TEXT,mapping=MAP,policy={})['ledger']['duplicate'],3)
  v=review(self.store,'job-plans','JP num,Task,Description\n900,10,Safety - changed wording\n',mapping=MAP,policy={})
  self.assertEqual(v['review_queue'][0]['key'],'900|10');self.assertEqual(v['review_queue'][0]['existing']['task_description'],'Safety - log into site')
 def test_missing_or_bad_sequence_rejected(self):
  v=review(self.store,'job-plans','JP num,Task,Description\n900,,No sequence\n900,1.5,Half step\n,10,No plan\n',mapping=MAP,policy={})
  self.assertEqual(v['ledger']['rejected'],3)
 def test_model_suggests_job_plan_fields(self):
  p=self.store.preview('job-plans','jp.csv',TEXT);self.assertEqual([s['target']for s in p['suggestions']],['job_plan_id','task_sequence','task_description'])

if __name__=='__main__':unittest.main(verbosity=2)
