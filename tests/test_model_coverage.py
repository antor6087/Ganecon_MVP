"""Improvement 4: wider column-mapping coverage for work-order headers (synthetic labels only)."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import ROOT
from mapping_model import Mapper,canonical
from train_model import corpus

class CoverageCase(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.mapper=Mapper(ROOT/'model.json');cls.rows=corpus()
 def score(self,split):
  cases=[r for r in self.rows if r['dataset']=='work-orders'and r['split']==split];preds=[self.mapper.suggest('work-orders',r['header'])['target']for r in cases]
  suggested=sum(p is not None for p in preds);correct=sum(p is not None and p==r['target']for p,r in zip(preds,cases))
  return suggested/len(cases),correct/suggested
 def test_original_held_out_coverage_improved_without_losing_precision(self):
  coverage,precision=self.score('test');self.assertGreaterEqual(coverage,.80);self.assertGreaterEqual(precision,.95)
 def test_export_style_held_out_headers(self):
  coverage,precision=self.score('export-test');self.assertGreaterEqual(coverage,.90);self.assertGreaterEqual(precision,.95)
 def test_export_set_is_disjoint_from_training_and_development(self):
  for dataset in ['work-orders']:
   export={canonical(r['header'])for r in self.rows if r['dataset']==dataset and r['split']=='export-test'}
   for split in ['train','development','test']:
    with self.subTest(split=split):self.assertFalse(export&{canonical(r['header'])for r in self.rows if r['dataset']==dataset and r['split']==split})
 def test_common_cmms_codes(self):
  for header,target in [('wonum','work_order_id'),('AUFNR','work_order_id'),('assetnum','equipment_id'),('EQUNR','equipment_id'),('TPLNR','functional_location'),('pmnum','pm_task_id'),('WOStatus','status'),('DateCompleted','completion_date')]:
   with self.subTest(header=header):self.assertEqual(self.mapper.suggest('work-orders',header)['target'],target)
 def test_generic_headers_still_abstain(self):
  for header in ['number','date','value','notes','id','type']:
   with self.subTest(header=header):self.assertIsNone(self.mapper.suggest('work-orders',header)['target'])

if __name__=='__main__':unittest.main(verbosity=2)
