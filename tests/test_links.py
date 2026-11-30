"""Improvement 3: work-order asset links are re-checked after every import, whichever dataset comes first."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,ROOT
from test_mvp import review

HEAD='Ticket Number,Machine Tag,Work Type,Completion Status,Reported Date,Actual Finish,Total Cost\n'

class LinkCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-link-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def sample(self,name):return(ROOT/'samples'/name).read_text(encoding='utf-8')
 def commit(self,kind,text):v=review(self.store,kind,text);return self.store.commit(v['validation_id'],True,True)

 def test_work_orders_first_then_assets_flags_unknown_equipment(self):
  wo=self.commit('work-orders',HEAD+'W1,P-101,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,1\nW2,X-999,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,1\nW3,,PM,COMP,2026-01-01T08:00:00Z,2026-01-01T09:00:00Z,1\n')
  self.assertFalse(wo['link_check']['asset_register']);self.assertEqual(wo['link_check']['unverified'],2)
  assets=self.commit('assets',self.sample('assets.csv'));check=assets['link_check']
  self.assertTrue(check['asset_register']);self.assertEqual((check['work_orders'],check['linked'],check['unlinked_count'],check['unassigned'],check['unverified']),(3,1,1,1,0))
  self.assertEqual([(u['work_order_id'],u['equipment_id'])for u in check['unlinked']],[('W2','X-999')])
  self.assertEqual(self.store.history()['links']['unlinked_count'],1)
 def test_later_asset_import_resolves_orphan(self):
  self.commit('work-orders',HEAD+'W2,X-999,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,1\n');self.commit('assets',self.sample('assets.csv'))
  self.assertEqual(self.store.link_report()['unlinked_count'],1)
  r=self.commit('assets','Machine Tag,Asset Name\nX-999,Spare pump\n')
  self.assertEqual(r['link_check']['unlinked_count'],0);self.assertEqual(r['link_check']['linked'],1)
 def test_assets_first_then_work_orders_all_linked(self):
  self.commit('assets',self.sample('assets.csv'));r=self.commit('work-orders',self.sample('maintenance.csv'))
  self.assertEqual((r['link_check']['linked'],r['link_check']['unlinked_count']),(5,0))
 def test_link_check_is_saved_with_the_import_result(self):
  r=self.commit('assets',self.sample('assets.csv'));self.assertEqual(self.store.result(r['upload_id'])['link_check']['assets'],3)
 def test_empty_workspace_report(self):
  report=self.store.link_report();self.assertEqual((report['work_orders'],report['asset_register']),(0,False))

if __name__=='__main__':unittest.main(verbosity=2)
