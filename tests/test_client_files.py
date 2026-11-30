"""Fixes found by running real client exports. Fixtures here are synthetic look-alikes, not client data."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store
from test_mvp import review

HEAD='Ticket Number,Machine Tag,Work Type,Completion Status\n'

class ClientFileCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-client-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()

 def test_maximo_open_statuses_recognised(self):
  rows=''.join(f'W{i},P-1,PM,{s}\n'for i,s in enumerate(['WSCH','APPR','WPLAN','HOLD','SCHEDULED']))
  v=review(self.store,'work-orders',HEAD+rows)
  self.assertEqual({r['data']['status']for r in v['rows']},{'OPEN'});self.assertFalse(any(i['field']=='status'for i in v['issues']))
 def test_report_total_rows_refused(self):
  v=review(self.store,'work-orders',HEAD+'W1,P-1,CM,COMP\nTotal,,,\nGrand Total,,,\nSubtotal,,,\n')
  self.assertEqual(v['ledger']['accepted'],1);self.assertEqual(v['ledger']['rejected'],3)
  self.assertTrue(all('total'in i['message']for i in v['issues']if i['severity']=='error'))
 def test_identifiers_containing_total_still_allowed(self):
  v=review(self.store,'work-orders',HEAD+'TOTAL-PLANT-1,P-1,CM,COMP\n');self.assertEqual(v['ledger']['accepted'],1)

if __name__=='__main__':unittest.main(verbosity=2)
