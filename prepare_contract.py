"""Extract a read-only canonical contract snapshot. Not needed to run the packaged app."""
from pathlib import Path
import hashlib,json,re
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parents[1]/'work/source-review/opti-main-dash-main/apps/functions/src/ingest/templates.ts'
text=SOURCE.read_text(encoding='utf-8')
datasets={}
for name,following in [('work-orders','assets'),('assets','pm-schedules')]:
 section=text.split(f'name: "{name}"',1)[1].split(f'name: "{following}"',1)[0]
 columns=[]
 for line in section.splitlines():
  match=re.search(r'wo\("([^"]+)", "([^"]+)", "([^"]+)", (true|false), "((?:[^"\\]|\\.)*)"',line)
  if match:
   key,label,kind,persisted,description=match.groups()
   limit=re.search(r'maxLength: (\d+)',line)
   columns.append({'key':key,'label':label,'type':kind,'required':'required: true'in line,'persisted':persisted=='true','max_length':int(limit[1])if limit else None,'description':description,'source_line':text[:text.index(line)].count('\n')+1})
 datasets[name]={'label':'Maintenance history'if name=='work-orders'else'Asset register','key':'work_order_id'if name=='work-orders'else'equipment_id','columns':columns}
assert len(datasets['work-orders']['columns'])==18 and len(datasets['assets']['columns'])==14
snapshot={'version':'ganecon-contract-1.0','source_file':'apps/functions/src/ingest/templates.ts','source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'datasets':datasets}
(ROOT/'contracts.json').write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
print(json.dumps({'fields':sum(len(d['columns'])for d in datasets.values()),'source_sha256':snapshot['source_sha256']}))
