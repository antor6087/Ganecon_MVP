"""Improvement 5 (optional part): Excel .xlsx upload, first worksheet, built with the standard library only."""
from pathlib import Path
import sys,tempfile,unittest,base64,io,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Store,Problem,xlsx_to_csv
from test_mvp import WO_MAP

def make_xlsx(rows,date_cells=(),date1904=False,extra=None):
 """rows: list of lists of str/float/None. Strings go to shared strings; date_cells are (row,col) numbers styled as dates."""
 shared=[];xml_rows=[]
 for r,values in enumerate(rows,1):
  cells=[]
  for c,v in enumerate(values,1):
   ref=''.join(chr(64+x)for x in ([c]if c<=26 else[c//26,c%26]))+str(r)
   if v is None:continue
   if isinstance(v,str):shared.append(v);cells.append(f'<c r="{ref}" t="s"><v>{len(shared)-1}</v></c>')
   else:style=' s="1"'if (r,c)in date_cells else'';cells.append(f'<c r="{ref}"{style}><v>{v}</v></c>')
  xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
 pr='<workbookPr date1904="1"/>'if date1904 else''
 ns='xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
 files={
  'xl/workbook.xml':f'<workbook {ns}>{pr}<sheets><sheet name="Orders" sheetId="1" r:id="rId1"/></sheets></workbook>',
  'xl/_rels/workbook.xml.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
  'xl/worksheets/sheet1.xml':f'<worksheet {ns}><sheetData>{"".join(xml_rows)}</sheetData></worksheet>',
  'xl/sharedStrings.xml':'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'+''.join(f'<si><t>{s}</t></si>'for s in shared)+'</sst>',
  'xl/styles.xml':'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="22"/></cellXfs></styleSheet>'}
 files.update(extra or{})
 out=io.BytesIO()
 with zipfile.ZipFile(out,'w')as z:
  for name,body in files.items():z.writestr(name,body)
 return base64.b64encode(out.getvalue()).decode()

class ExcelCase(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='ganecon-excel-test-');self.store=Store(self.temp.name)
 def tearDown(self):self.temp.cleanup()

 def test_first_sheet_converted_with_dates_numbers_and_gaps(self):
  # 46023.3333333333 = 2026-01-01 08:00 in the 1900 date system.
  text,source=xlsx_to_csv(make_xlsx([['Ticket Number','Reported Date','Total Cost','Note'],['W1',46023.3333333333,300,None],['W2',46023,12.5,'pump, seal']],date_cells={(2,2),(3,2)}))
  self.assertEqual(text,'Ticket Number,Reported Date,Total Cost,Note\nW1,2026-01-01T08:00:00,300,\nW2,2026-01-01,12.5,"pump, seal"\n')
  self.assertEqual((source['source_format'],source['sheet']),('xlsx','Orders'));self.assertEqual(len(source['source_sha256']),64)
 def test_1904_date_system(self):
  text,_=xlsx_to_csv(make_xlsx([['Reported Date'],[44561]],date_cells={(2,1)},date1904=True));self.assertIn('2026-01-01',text)
 def test_excel_import_still_needs_reviewed_timezone(self):
  payload=make_xlsx([['Ticket Number','Reported Date','Actual Finish'],['W1',46023.3333333333,46023.4166666667]],date_cells={(2,2),(2,3)})
  def run(policy):
   p=self.store.preview('work-orders','orders.xlsx',None,payload);self.assertEqual(p['source']['source_format'],'xlsx')
   return self.store.validate({'preview_id':p['id'],'reviewer':'QA','policy':policy,'mapping':[{'source':h,'target':WO_MAP.get(h),'approved':True}for h in p['headers']]})
  self.assertEqual(run({'time_origin':'reported'})['ledger']['rejected'],1)
  v=run({'time_origin':'reported','utc_offset':'+10:00'});self.assertEqual(v['ledger']['accepted'],1)
  self.assertEqual(v['rows'][0]['data']['start_date'],'2025-12-31T22:00:00Z');self.assertEqual(v['provenance']['source']['sheet'],'Orders')
  r=self.store.commit(v['validation_id'],True,True);self.assertEqual(self.store.result(r['upload_id'])['provenance']['source']['source_format'],'xlsx')
 def test_bad_workbooks_refused(self):
  bomb=make_xlsx([['A'],['1']],extra={'xl/sharedStrings.xml':'<!DOCTYPE x [<!ENTITY a "aaaa">]><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>&a;</t></si></sst>'})
  for payload in ['not base64!!',base64.b64encode(b'plain text, not a zip').decode(),bomb,make_xlsx([])]:
   with self.subTest(payload=payload[:20]),self.assertRaises(Problem):xlsx_to_csv(payload)
 def test_csv_path_unchanged(self):
  p=self.store.preview('assets','a.csv','Machine Tag\nA\n');self.assertEqual(p['source'],{'source_format':'csv'})

if __name__=='__main__':unittest.main(verbosity=2)
