"""Improvement 2: conflicting rows go to a review queue, and reviewers can correct cells."""
from pathlib import Path
import sys,tempfile,unittest,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,Problem,ROOT
from test_mvp import WO_MAP

HEAD='Ticket Number,Machine Tag,Work Type,Completion Status,Reported Date,Actual Finish,Total Cost\n'

def check(store,text,corrections=None,resolutions=None,kind='work-orders',mapping=None):
 p=store.preview(kind,'review.csv',text);targets=mapping or WO_MAP
 decisions=[{'source':h,'target':targets.get(h),'approved':True,'unit':'embedded'}for h in p['headers']]
 return store.validate({'preview_id':p['id'],'mapping':decisions,'reviewer':'Synthetic reviewer','policy':{'currency':'AUD','time_origin':'reported'},'corrections':corrections or[],'resolutions':resolutions or[]})

class ReviewCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-review-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 CONFLICT=HEAD+'W1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,300\nW1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T12:00:00Z,300\nW2,P-1,PM,COMP,2026-01-02T08:00:00Z,2026-01-02T09:00:00Z,50\n'

 def test_unresolved_conflict_goes_to_review_queue(self):
  v=check(self.store,self.CONFLICT)
  self.assertEqual(v['ledger'],{'accepted':1,'rejected':2,'duplicate':0,'blank':0,'parsed':3})
  self.assertEqual(len(v['review_queue']),1);q=v['review_queue'][0]
  self.assertEqual(q['key'],'W1');self.assertEqual([c['record']for c in q['candidates']],[2,3]);self.assertIsNone(q['existing'])
 def test_reviewer_keeps_one_conflicting_record(self):
  v=check(self.store,self.CONFLICT,resolutions=[{'key':'W1','keep':3}])
  self.assertEqual(v['ledger']['accepted'],2);self.assertEqual(v['review_queue'],[])
  self.assertEqual({i['record']:i['status']for i in v['rows']},{2:'rejected',3:'accepted',4:'accepted'})
  r=self.store.commit(v['validation_id'],True,True);self.assertEqual(r['analytics']['mean_restore_hours'],4)
  self.assertEqual(r['provenance']['conflict_decisions'],[{'key':'W1','keep':3}])
 def test_replacing_existing_record_archives_previous_version(self):
  first=check(self.store,HEAD+'W1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,300\n');self.store.commit(first['validation_id'],True,True)
  changed=HEAD+'W1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,450\n'
  v=check(self.store,changed);self.assertEqual(v['ledger']['rejected'],1);self.assertEqual(v['review_queue'][0]['existing']['cost_total'],300)
  v=check(self.store,changed,resolutions=[{'key':'W1','keep':2}]);self.assertEqual(v['ledger']['accepted'],1)
  r=self.store.commit(v['validation_id'],True,True)
  with self.store.connect()as db:
   self.assertEqual(json.loads(db.execute("SELECT data FROM records WHERE natural_key='W1'").fetchone()['data'])['cost_total'],450)
   old=db.execute("SELECT data,replaced_by FROM record_history WHERE natural_key='W1'").fetchone()
  self.assertEqual(json.loads(old['data'])['cost_total'],300);self.assertEqual(old['replaced_by'],r['upload_id'])
 def test_reviewer_keeps_existing_record(self):
  first=check(self.store,HEAD+'W1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,300\n');self.store.commit(first['validation_id'],True,True)
  v=check(self.store,HEAD+'W1,P-1,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,450\n',resolutions=[{'key':'W1','keep':'existing'}])
  self.assertEqual(v['ledger']['rejected'],1);self.assertEqual(v['review_queue'],[]);self.assertFalse(any(i['severity']=='error'for i in v['issues']))
 def test_cell_correction_fixes_rejected_row_and_keeps_original(self):
  bad=HEAD+'W1,P-1,CM,COMP,03/04/2026,2026-04-03T12:00:00Z,300\n'
  self.assertEqual(check(self.store,bad)['ledger']['rejected'],1)
  v=check(self.store,bad,corrections=[{'record':2,'source':'Reported Date','value':'2026-04-03T08:00:00Z'}])
  self.assertEqual(v['ledger']['accepted'],1);row=v['rows'][0]
  self.assertEqual(row['raw']['Reported Date'],'03/04/2026');self.assertEqual(row['data']['start_date'],'2026-04-03T08:00:00Z')
  self.assertTrue(any(t.get('corrected')=='2026-04-03T08:00:00Z'and t['original']=='03/04/2026'for t in row['transforms']))
  self.assertEqual(v['provenance']['corrections'][0]['record'],2)
 def test_correcting_identifier_resolves_conflict(self):
  v=check(self.store,self.CONFLICT,corrections=[{'record':3,'source':'Ticket Number','value':'W1-B'}])
  self.assertEqual(v['ledger']['accepted'],3);self.assertEqual(v['review_queue'],[])
 def test_commit_uses_saved_edits_not_browser_rows(self):
  v=check(self.store,self.CONFLICT,resolutions=[{'key':'W1','keep':2}]);r=self.store.commit(v['validation_id'],True,True)
  self.assertEqual(r['ledger']['accepted'],2);self.assertEqual(self.store.history()['counts']['work-orders'],2)
 def test_invalid_edits_refused(self):
  for corrections,resolutions in [([{'record':99,'source':'Ticket Number','value':'X'}],[]),([{'record':2,'source':'Nope','value':'X'}],[]),([{'record':2,'source':'Ticket Number','value':5}],[]),([{'record':2,'source':'Ticket Number','value':'A'},{'record':2,'source':'Ticket Number','value':'B'}],[]),([],[{'key':'W1','keep':'first'}]),([],[{'key':'W9','keep':2}]),([],[{'key':'W1','keep':'existing'}])]:
   with self.subTest(corrections=corrections,resolutions=resolutions),self.assertRaises(Problem):check(self.store,self.CONFLICT,corrections,resolutions)
 def test_asset_conflicts_use_the_same_queue(self):
  amap={'Machine Tag':'equipment_id','Asset Name':'equipment_description'}
  v=check(self.store,'Machine Tag,Asset Name\nA,First\nA,Second\n',kind='assets',mapping=amap,resolutions=[{'key':'A','keep':3}])
  self.assertEqual(v['ledger']['accepted'],1);self.assertEqual(v['rows'][1]['data']['equipment_description'],'Second')

if __name__=='__main__':unittest.main(verbosity=2)
