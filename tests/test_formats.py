"""Improvement 1: real-world cost and date formats, accepted only after the reviewer declares them."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,Problem,cost_amount,reviewed_datetime
from test_mvp import review

WO='Ticket Number,Reported Date,Actual Finish,Total Cost\n'
MAP={'Ticket Number':'work_order_id','Reported Date':'start_date','Actual Finish':'completion_date','Total Cost':'cost_total'}

class FormatCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-format-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()

 def test_grouped_costs_need_declared_format(self):
  self.assertEqual(cost_amount('$1,200','grouped','AUD')[0],1200)
  self.assertEqual(cost_amount('AUD 1,200.50','grouped','AUD')[0],1200.5)
  self.assertEqual(cost_amount('1200 AUD','grouped','AUD')[0],1200)
  self.assertEqual(cost_amount('£75','grouped','GBP')[0],75)
  with self.assertRaises(ValueError):cost_amount('$1,200','plain','AUD')
 def test_grouped_costs_still_refuse_ambiguity(self):
  for value in ['1.200,50','1,20','-5','(300)','$-5','12,00,000','about 300','€5','USD 5','AUD 5 AUD']:
   with self.subTest(value=value),self.assertRaises(ValueError):cost_amount(value,'grouped','AUD')
 def test_dates_follow_declared_order(self):
  self.assertEqual(reviewed_datetime('03/04/2026 08:00','DMY','Z',True),'2026-04-03T08:00:00Z')
  self.assertEqual(reviewed_datetime('03/04/2026 08:00','MDY','Z',True),'2026-03-04T08:00:00Z')
  self.assertEqual(reviewed_datetime('2026/04/03 08:00','YMD','Z',True),'2026-04-03T08:00:00Z')
  self.assertEqual(reviewed_datetime('03/04/2026 8:00 PM','DMY','+10:00',True),'2026-04-03T10:00:00Z')
  self.assertEqual(reviewed_datetime('5 Jan 2026 14:30','DMY','+11:00',True),'2026-01-05T03:30:00Z')
  self.assertEqual(reviewed_datetime('Jan 5, 2026 14:30','MDY','Z',True),'2026-01-05T14:30:00Z')
  self.assertEqual(reviewed_datetime('03.04.2026','DMY','',False),'2026-04-03')
 def test_dates_still_refuse_guesses(self):
  cases=[('03/04/26 08:00','DMY','Z'),('03/04/2026','DMY','Z'),('31/02/2026 08:00','DMY','Z'),('03/04/2026 08:00','DMY',''),('03/04/2026 13:00 PM','DMY','Z'),('5 Foo 2026 08:00','DMY','Z'),('03/04/2026 08:00','iso','Z')]
  for value,fmt,offset in cases:
   with self.subTest(value=value,fmt=fmt),self.assertRaises(ValueError):reviewed_datetime(value,fmt,offset,True)
 def test_default_policy_keeps_strict_behaviour(self):
  v=review(self.store,'work-orders',WO+'W1,03/04/2026 08:00,03/04/2026 10:00,"$1,200"\n',mapping=MAP)
  self.assertEqual(v['ledger']['rejected'],1);self.assertEqual({i['field']for i in v['issues']if i['severity']=='error'},{'start_date','completion_date','cost_total'})
 def test_declared_formats_import_with_recorded_conversions(self):
  policy={'currency':'AUD','time_origin':'reported','date_format':'DMY','utc_offset':'+10:00','cost_format':'grouped'}
  v=review(self.store,'work-orders',WO+'W1,03/04/2026 08:00,03/04/2026 10:00,"$1,200"\n',mapping=MAP,policy=policy)
  self.assertEqual(v['ledger']['accepted'],1);row=v['rows'][0]
  self.assertEqual(row['data']['start_date'],'2026-04-02T22:00:00Z');self.assertEqual(row['data']['cost_total'],1200)
  self.assertEqual({t['original']for t in row['transforms']},{'03/04/2026 08:00','03/04/2026 10:00','$1,200'})
  self.assertEqual(v['provenance']['policy']['date_format'],'DMY')
 def test_offset_allows_iso_local_times(self):
  v=review(self.store,'work-orders','Ticket Number,Reported Date\nW1,2026-01-01T10:00:00\n',mapping=MAP,policy={'time_origin':'reported','utc_offset':'+10:00'})
  self.assertEqual(v['rows'][0]['data']['start_date'],'2026-01-01T00:00:00Z')
 def test_invalid_format_decisions_refused(self):
  for policy in [{'time_origin':'reported','date_format':'DDMMYY'},{'time_origin':'reported','utc_offset':'AEST'},{'time_origin':'reported','currency':'AUD','cost_format':'guess'}]:
   with self.subTest(policy=policy),self.assertRaises(Problem):review(self.store,'work-orders',WO+'W1,,,1\n',mapping=MAP,policy=policy)
 def test_format_change_changes_lineage(self):
  text=WO+'W1,2026-01-01T10:00:00Z,2026-01-01T12:00:00Z,5\n';base={'currency':'AUD','time_origin':'reported'}
  a=review(self.store,'work-orders',text,mapping=MAP,policy=base);b=review(self.store,'work-orders',text,mapping=MAP,policy=base|{'cost_format':'grouped'})
  self.assertNotEqual(a['provenance']['mapping_version'],b['provenance']['mapping_version'])

class CellLimitCase(unittest.TestCase):
 def test_cells_up_to_15000_characters_accepted(self):
  from core import parse_csv,MAX_CELL
  self.assertEqual(MAX_CELL,15000);self.assertEqual(len(parse_csv('id,notes\nA,'+'x'*15000)[1][0]['values'][1]),15000)
  with self.assertRaises(Problem)as e:parse_csv('id,notes\nA,'+'x'*15001)
  self.assertIn('15,000',e.exception.message)

if __name__=='__main__':unittest.main(verbosity=2)
