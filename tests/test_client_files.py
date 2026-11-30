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
 def test_mac_export_characters_repaired_only_when_declared(self):
  text='Ticket Number,Work Description\nW1,"IdentifyÊany RCD Õs ÔSign OffÕ Ð Capital"\nW2,"Café École"\n'
  mapping={'Ticket Number':'work_order_id','Work Description':'description'}
  plain=review(self.store,'work-orders',text,mapping=mapping)
  self.assertEqual(plain['rows'][0]['data']['description'],'IdentifyÊany RCD Õs ÔSign OffÕ Ð Capital')
  fixed=review(self.store,'work-orders',text,mapping=mapping,policy={'currency':'AUD','time_origin':'reported','text_repair':'macroman'})
  self.assertEqual(fixed['rows'][0]['data']['description'],'Identify any RCD ’s ‘Sign Off’ – Capital')
  self.assertEqual(fixed['rows'][1]['data']['description'],'Café École')
  self.assertTrue(any(t['rule'].endswith('macroman-repair')and t['original'].startswith('IdentifyÊ')for t in fixed['rows'][0]['transforms']))
 def test_date_only_values_read_as_midnight_when_declared(self):
  text='Ticket Number,Work Type,Completion Status,Reported Date,Actual Finish\nW1,CM,COMP,20/03/2025,22/03/2025\nW2,CM,COMP,1/06/2026,1/06/2026\nW3,CM,COMP,1/06/2026 08:00,1/06/2026 10:30\n'
  mapping={'Ticket Number':'work_order_id','Work Type':'maintenance_type','Completion Status':'status','Reported Date':'start_date','Actual Finish':'completion_date'}
  strict=review(self.store,'work-orders',text,mapping=mapping,policy={'time_origin':'reported','date_format':'DMY','utc_offset':'+10:00'})
  self.assertEqual(strict['ledger']['rejected'],2)
  v=review(self.store,'work-orders',text,mapping=mapping,policy={'time_origin':'reported','date_format':'DMY','utc_offset':'+10:00','date_only':'midnight'})
  self.assertEqual(v['ledger']['accepted'],3);self.assertEqual(v['rows'][0]['data']['start_date'],'2025-03-19T14:00:00Z')
  a=v['analytics'];self.assertEqual(a['excluded'],{'non_positive_interval':1});self.assertEqual(a['qualifying_records'],2);self.assertTrue(a['precision'].startswith('day'))
 def test_date_only_needs_offset_and_known_choice(self):
  from core import Problem
  for policy in [{'time_origin':'reported','date_only':'midnight'},{'time_origin':'reported','utc_offset':'Z','date_only':'noon'}]:
   with self.subTest(policy=policy),self.assertRaises(Problem):review(self.store,'work-orders','Ticket Number\nW1\n',mapping={'Ticket Number':'work_order_id'},policy=policy)
 def test_iso_date_only_with_declaration(self):
  v=review(self.store,'work-orders','Ticket Number,Reported Date\nW1,2026-01-05\n',mapping={'Ticket Number':'work_order_id','Reported Date':'start_date'},policy={'time_origin':'reported','utc_offset':'Z','date_only':'midnight'})
  self.assertEqual(v['rows'][0]['data']['start_date'],'2026-01-05T00:00:00Z')
 def test_criticality_non_means_not_assessed(self):
  v=review(self.store,'assets','Machine Tag,Criticality\nA,NON\nB,HIGH\nC,Low\nD,\nE,maybe\n',mapping={'Machine Tag':'equipment_id','Criticality':'criticality_rating'})
  self.assertEqual([r['data']['criticality_rating']if r['data']else None for r in v['rows']],[None,4,2,None,None])
  self.assertEqual(v['ledger']['accepted'],4);self.assertEqual(v['ledger']['rejected'],1)
  self.assertTrue(any(i['severity']=='warning'and'not assessed'in i['message']for i in v['issues']))
  self.assertEqual(v['rows'][0]['transforms'][0]['meaning'],'not assessed')
 def test_unknown_text_repair_refused(self):
  from core import Problem
  with self.assertRaises(Problem):review(self.store,'work-orders','Ticket Number\nW1\n',mapping={'Ticket Number':'work_order_id'},policy={'time_origin':'reported','text_repair':'guess'})

if __name__=='__main__':unittest.main(verbosity=2)
