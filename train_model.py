"""Reproducible synthetic labels, separated train/development/held-out sets."""
from pathlib import Path
import json
from mapping_model import fit,predict,canonical,fingerprint,MODEL_VERSION
ROOT=Path(__file__).resolve().parent
# Each tuple: training aliases; development aliases; six held-out headers.
LABELS={
'work-orders':{
'work_order_id':('work order id|workorder number|wonum|ticket number|maintenance order|job reference|work ticket|order reference','maintenance ticket number|service order reference','work ticket ref|maintenance ticket identifier|workorder reference code|repair order number|service ticket identifier|maintenance order reference'),
'equipment_id':('equipment id|assetnum|asset number|machine tag|equipment number|machine id|asset reference|equipment tag','plant machine number|equipment reference number','plant equipment reference|machine asset identifier|equipment reference code|asset tag number|machine identifier code|asset record reference'),
'maintenance_type':('maintenance type|worktype|work type|maintenance category|repair type|service category|maintenance class|intervention type','maintenance work category|repair work classification','service work category|maintenance intervention category|repair category code|work classification type|type of maintenance work|maintenance activity class'),
'description':('description|work description|job summary|fault description|work order description|maintenance notes|repair narrative|service details','maintenance work narrative|work summary details','repair job description|fault narrative text|maintenance activity description|work order narrative|service activity details|maintenance job summary'),
'status':('status|work order status|completion status|job status|order state|work state|ticket status|workflow state','work completion state|service ticket status','maintenance order state|work ticket state|job completion state|repair order status|work progress status|maintenance completion status'),
'priority':('priority|work priority|urgency|priority code|job priority|work urgency|priority level|urgency rating','maintenance urgency level|work priority ranking','maintenance priority code|job urgency level|service priority rating|work order urgency|repair priority ranking|priority of maintenance'),
'start_date':('start date|reportdate|reported date|report time|issue reported at|work opened|reported timestamp|start timestamp','maintenance report timestamp|work order opening date','incident reported timestamp|maintenance ticket raised at|work reported on|job opened timestamp|reported time stamp|maintenance start timestamp'),
'completion_date':('completion date|actfinish|actual finish|completed at|finish timestamp|work completed|completion timestamp|job closed date','actual work finish time|maintenance completion timestamp','job finished timestamp|repair completed time|maintenance finished at|actual completion timestamp|work completion time stamp|ticket closed timestamp'),
'failure_mode':('failure mode|failurecode|failure code|failure category|failure mechanism|fault code|breakdown mode|problem code','equipment failure classification|fault mode code','breakdown mechanism code|failure classification code|fault category code|equipment failure mode|failure mechanism label|breakdown fault category'),
'root_cause':('root cause|causecode|cause code|failure cause|root cause code|underlying cause|fault cause|cause category','underlying failure cause|fault cause classification','failure root cause code|underlying fault cause|cause of equipment failure|root cause category|breakdown cause code|diagnosed underlying cause'),
'corrective_action':('corrective action|remedycode|remedy code|repair action|action taken|remedial work|repair remedy|restoration action','corrective work performed|repair remedy description','remedy action taken|equipment restoration action|corrective repair steps|repair work performed|restoration work description|remedial action description'),
'downtime_hours':('downtime hours|downtime|outage duration|downtime minutes|time unavailable|unavailable hours|equipment downtime|outage hours','equipment outage duration|unavailable duration minutes','asset outage time|machine downtime mins|duration unavailable|equipment unavailability time|out of service duration|breakdown downtime duration'),
'cost_labor':('cost labor|labor cost|labour cost|technician cost|labour expense|labor charge|labour amount|craft cost','maintenance labour charge|repair labor expense','technician labour expense|work labour amount|maintenance labor amount|labour charges total|repair labour charge|craft labour cost'),
'cost_materials':('cost materials|material cost|parts cost|spares cost|materials expense|parts charge|material amount|replacement parts cost','maintenance parts expense|repair materials charge','replacement materials expense|work parts amount|maintenance spares amount|materials charges total|repair parts charge|spare parts expense'),
'cost_total':('cost total|total cost|totalcost|maintenance cost|total expense|work order cost|total charge|job cost','maintenance total expense|repair total cost','total maintenance expense|overall repair cost|work order total amount|total job charges|all maintenance costs|total intervention cost'),
'technician':('technician|lead technician|craftsperson|assigned technician|mechanic|maintenance person|repair technician|technician name','assigned maintenance mechanic|lead craftsperson name','repair mechanic name|maintenance technician assigned|person performing repair|lead maintenance technician|responsible craftsperson|assigned repair specialist'),
'functional_location':('functional location|location|plant location|site area|facility location|asset location|location path|installed location','maintenance site location|equipment location path','plant functional area|asset installation location|site location path|facility functional location|installed equipment location|maintenance location code'),
'pm_task_id':('pm task id|pmnum|pm number|preventive task|pm reference|preventive maintenance id|pm schedule id|preventive order reference','preventive maintenance reference|pm task number','preventive maintenance task number|pm schedule reference|preventive task identifier|linked preventive maintenance id|pm work reference|preventative maintenance number'),
},
'assets':{
'equipment_id':('equipment id|assetnum|asset number|machine tag|equipment number|machine id|asset reference|equipment tag','plant machine number|equipment reference number','plant equipment reference|machine asset identifier|equipment reference code|asset tag number|machine identifier code|asset record reference'),
'equipment_description':('equipment description|description|asset description|machine description|asset name|equipment name|equipment details|machine name','plant asset description|machine details text','equipment descriptive text|asset narrative description|plant equipment name|machine descriptive name|asset description text|equipment identity description'),
'asset_type':('asset type|equipment type|machine type|asset category|equipment category|machine category|equipment family|asset family','machine family type|equipment type category','equipment family category|asset machine category|type of equipment|machine equipment category|equipment category type|asset type classification'),
'asset_class':('asset class|equipment class|machine class|asset classification|equipment classification|machine classification|equipment subclass|asset subclass','machine subclass|asset class code','equipment technical class|asset subclass code|equipment class label|machine classification code|technical equipment classification|asset class label'),
'functional_location':('functional location|location|plant location|site area|facility location|asset location|location path|installed location','equipment site location|equipment location path','plant functional area|asset installation location|site location path|facility functional location|installed equipment location|maintenance location code'),
'criticality_rating':('criticality rating|criticality|asset criticality|criticality score|criticality rank|criticality grade|asset importance|criticality level','equipment criticality rank|asset criticality score','equipment criticality rating|asset criticality level|criticality ranking code|machine criticality score|equipment importance rating|asset criticality grade'),
'manufacturer':('manufacturer|maker|vendor|oem|equipment maker|asset manufacturer|manufacturer name|supplier name','equipment manufacturer name|original equipment manufacturer','machine manufacturer name|asset maker name|equipment vendor name|manufacturer company|original manufacturer name|equipment supplier name'),
'model':('model|model number|model name|equipment model|model code|machine model|oem model|model designation','manufacturer model number|equipment model code','machine model designation|asset model number|manufacturer model code|equipment model label|oem model number|model identification code'),
'status':('status|asset status|equipment status|operating status|asset state|machine status|equipment state|operating state','machine operating state|equipment operational status','asset operating state|machine operational status|equipment service state|operating state code|asset service status|equipment operation status'),
'installation_date':('installation date|installed date|installed on|installation time|date installed|install date|asset installed|installation timestamp','equipment installed date|asset installation time','machine installation date|equipment installed on|date of installation|asset install timestamp|plant installation date|equipment installation timestamp'),
'commission_date':('commission date|commissioning date|commissioned on|commissioned date|date commissioned|in service date|commission timestamp|commissioning time','equipment commissioned date|asset commissioning time','machine commissioning date|equipment commissioned on|date of commissioning|asset commission timestamp|plant commissioning date|equipment commissioning timestamp'),
'operating_hours':('operating hours|run hours|runtime hours|hours operated|running hours|cumulative hours|hour meter|service hours','machine running hours|equipment operating time','cumulative operating time|machine hour meter|equipment runtime hours|total running hours|asset operating time|total hours operated'),
'mtbf_hours':('mtbf hours|mtbf|mean time between failures|vendor mtbf|expected mtbf|stated mtbf|failure interval hours|average failure interval','vendor stated mtbf|expected failure interval','mean time between breakdowns|manufacturer mtbf hours|stated mean failure interval|expected mtbf hours|equipment mtbf estimate|vendor failure interval'),
'failure_count':('failure count|number of failures|failure total|breakdown count|failures recorded|historic failures|total breakdowns|failure events','historical failure count|recorded breakdown count','total failure events|historical breakdown total|number of breakdown events|asset failure count|cumulative failure count|recorded failure total'),
}}

def corpus():
 rows=[]
 for dataset,fields in LABELS.items():
  for target,groups in fields.items():
   for split,group in zip(('train','development','test'),groups):
    for header in group.split('|'):rows.append({'dataset':dataset,'target':target,'header':header,'split':split})
 # Genuine ambiguous/unrelated headers have an independent expected abstention.
 for dataset in LABELS:
  for header in ['number','date','value','notes']:rows.append({'dataset':dataset,'target':None,'header':header,'split':'test'})
 for dataset in LABELS:
  sets={split:{canonical(r['header'])for r in rows if r['dataset']==dataset and r['split']==split}for split in ['train','development','test']}
  assert not(sets['train']&sets['test']or sets['train']&sets['development']or sets['development']&sets['test']),(dataset,'header leakage')
 return rows

def train():
 rows=corpus();contracts=json.loads((ROOT/'contracts.json').read_text())
 doc={'version':MODEL_VERSION,'corpus_sha256':fingerprint(rows),'contract_sha256':fingerprint(contracts),'datasets':{},'split_policy':'Disjoint normalised headers within each dataset. Fit on training only; thresholds selected using development only. Test labels excluded.'}
 for dataset in LABELS:
  allowed={c['key']for c in contracts['datasets'][dataset]['columns']};assert allowed==set(LABELS[dataset])
  subset=[r for r in rows if r['dataset']==dataset and r['split']=='train'];dev=[r for r in rows if r['dataset']==dataset and r['split']=='development'];model=fit(subset)
  candidates=[]
  for threshold in [.18,.24,.30,.36,.42,.48,.54]:
   for margin in [.02,.04,.06,.08,.12]:
    predictions=[predict(model,r['header'],threshold,margin)['target']for r in dev]
    accepted=sum(p is not None for p in predictions);correct=sum(p==r['target']for p,r in zip(predictions,dev))
    precision=correct/accepted if accepted else 0
    candidates.append((precision>=.95,correct,precision,accepted,-threshold,-margin,threshold,margin))
  chosen=max(candidates)
  doc['datasets'][dataset]={'model':model,'threshold':chosen[-2],'margin':chosen[-1],'development_cases':len(dev),'development_precision':chosen[2],'development_accepted':chosen[3]}
 (ROOT/'model.json').write_text(json.dumps(doc,sort_keys=True,separators=(',',':')),encoding='utf-8')
 (ROOT/'model_corpus.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
 print(json.dumps({'train':sum(r['split']=='train'for r in rows),'development':sum(r['split']=='development'for r in rows),'held_out':sum(r['split']=='test'for r in rows),'model_sha256':fingerprint(doc),'development':{k:{a:v[a]for a in ['threshold','margin','development_precision','development_accepted']}for k,v in doc['datasets'].items()}}))

if __name__=='__main__':train()
