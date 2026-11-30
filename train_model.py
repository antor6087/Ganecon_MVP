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
},
'job-plans':{
'job_plan_id':('jp num|jpnum|job plan|job plan id|job plan number|plan number|job plan no|jp id','job plan reference|jp number','job plan code|maintenance job plan id|jp ref|plan identifier|job plan num|jp code'),
'task_sequence':('task|task id|task number|task no|sequence|step|step number|task seq','task sequence number|step no','sequence number|task order|operation number|task step|seq no|job step'),
'task_description':('description|task description|task details|instruction|task text|step description|work instruction|activity description','task instruction text|step details','task instructions|operation description|work step description|task narrative|instruction text|step text'),
'job_plan_description':('job plan description|plan description|job plan title|jp description|plan title|job plan name','job plan summary|jp title','plan name|job plan heading|jp name|title of job plan|plan summary text|job plan label'),
},
'pm-schedules':{
'pm_task_id':('pm task id|pmnum|pm number|pm id|preventive maintenance number|pm schedule id|pm reference|pm code','pm schedule number|preventive task number','pm identifier|pm num|maintenance schedule id|pm task number|preventive schedule reference|pm ref'),
'job_plan_id':('job plan id|jpnum|jp num|job plan number|job plan|plan number|jp id|job plan no','linked job plan|job plan reference','jp number|job plan code|associated job plan|jp ref|job plan num|plan id'),
'pm_task_description':('pm task description|pm description|pm title|schedule description|pm name|preventive task description|pm details|schedule title','pm summary|preventive maintenance description','pm task title|schedule name|pm text|description of pm|preventive schedule title|pm label'),
'job_plan_description':('job plan description|jp description|plan description|job plan title|job plan name|plan title','job plan summary|jp title','jp name|plan name|title of job plan|job plan heading|plan summary|job plan label'),
'equipment_id':('equipment id|assetnum|asset number|machine tag|equipment number|asset id|asset tag|equipment no','plant machine number|equipment reference number','asset reference|machine identifier|equipment code|asset no|unit id|equipment ref'),
'frequency':('frequency|interval|freq|frequency value|pm frequency|schedule interval|repeat every|cycle','frequency interval|recurrence interval','interval value|freq value|schedule frequency|repeat interval|pm interval|cycle length'),
'frequency_unit':('frequency unit|interval unit|freq unit|frequency units|unit of frequency|interval units|period unit|cycle unit','frequency period|recurrence unit','freq units|interval period|schedule unit|unit of interval|frequency uom|time unit'),
'executions_per_year':('executions per year|occurrences per year|times per year|annual executions','annual occurrences|per annum count','count per year|yearly executions|executions annually|annual frequency count|times a year|occurrences annually'),
'estimated_hours':('estimated hours|est hours|planned hours|estimated duration|labour hours|estimated labor hours|planned duration|job hours','estimated time|planned labour hours','est duration|estimated work hours|planned labor hours|hours estimate|est labour hours|duration hours'),
'assigned_craft':('assigned craft|craft|trade|lead craft|work group|crew|craft code|assigned trade','craft group|trade group','assigned work group|labour craft|craft type|trade code|responsible craft|assigned crew'),
'cost_per_execution':('cost per execution|cost per occurrence|pm cost|total pm cost|execution cost|cost per job|planned cost|cost per visit','cost each time|per execution cost','cost per pm|pm total cost|cost per service|unit execution cost|planned cost per pm|occurrence cost'),
'labor_cost':('labor cost|labour cost|labour|labor|technician cost|labour amount|labor costs|craft cost','planned labour cost|labour charge','labour costs|planned labor cost|labor amount|labour expense|technician labour cost|craft labour cost'),
'parts_cost':('parts cost|material cost|materials cost|parts|spares cost|materials|material costs|spare parts cost','planned parts cost|parts charge','parts costs|planned material cost|spares amount|materials expense|parts amount|material charges'),
'service_cost':('service cost|services cost|contractor cost|services|external cost|subcontract cost|service charge|vendor cost','planned service cost|contractor charge','service costs|contractor charges|external services cost|vendor charges|subcontractor cost|outside services cost'),
'status':('status|pm status|schedule status|active status|state|pm state|record status|schedule state','pm schedule status|active state','status of pm|pm active flag|schedule active status|pm status code|current pm status|schedule record status'),
'functional_location':('functional location|location|func loc|floc|site location|location code|location id|asset location','functional location id|location reference','location number|functional loc|site code|location identifier|plant location|location ref'),
'functional_location_description':('functional location description|location description|location name|site name|floc description|func loc description','functional location name|location title','location desc|site description|name of location|functional location text|floc name|location label'),
}}

# Coverage extension (work orders, v1.1). Synthetic CMMS-export vocabulary (Maximo, SAP PM and
# generic spreadsheet styles), authored without real client data. Each tuple: extra training
# aliases; extra development aliases. The original held-out test headers above are unchanged.
EXTRA_WORK_ORDERS={
'work_order_id':('aufnr|order number|wo number|wo id|work order no|job number|job id|service request number|job card number|maintenance order number','job card ref|order no'),
'equipment_id':('equnr|asset id|asset tag|equipment no|equipment code|machine number|asset code|unit id|tag number|plant item number','unit number|equipment identifier'),
'maintenance_type':('order type|wo type|job type|work order type|activity type|maintenance activity type|task type|work category','job category|order category'),
'description':('short text|long description|job description|task description|problem description|work requested|job details|wo description','request description|problem summary'),
'status':('wo status|order status|system status|user status|current status|job state|status code','job status code|work order state'),
'priority':('prio|wo priority|order priority|priority rank|urgency code|priority class','job urgency|priority category'),
'start_date':('reported on|date reported|created date|created on|request date|notification date|malfunction start|breakdown start|date raised|opened at','request created at|notification created'),
'completion_date':('end time|finish time|finish date|closed date|date completed|completed on|actual end|end date|malfunction end|resolved at|close time|date closed','job end time|work end date'),
'failure_mode':('damage code|problem type|failure type|symptom|symptom code|malfunction type|object part code','damage type|failure symptom'),
'root_cause':('root cause description|cause details|cause narrative|cause|reason code|cause of failure|failure reason|rca|root cause analysis|cause text','failure reason code|cause description'),
'corrective_action':('action description|remedy description|corrective action text|remedy|repair done|resolution|fix applied|activity performed|work done|action code|remedy text','resolution notes|fix description'),
'downtime_hours':('down time|downtime hrs|breakdown duration|outage time|machine down time|hours down|stoppage duration|lost production hours','stoppage time|downtime duration'),
'cost_labor':('labour|labor|labor costs|internal labour cost|man hour cost|personnel cost|actual labor cost|labour hours cost','labour total|workforce cost'),
'cost_materials':('parts cost total|material total|materials|parts|material costs|spare parts|inventory cost|actual material cost|stock items cost|consumables cost','parts total|material charges'),
'cost_total':('actual cost|total actual cost|wo cost|overall cost|grand total|total spend|order total cost|sum of costs','actual total|order cost'),
'technician':('completed by|carried out by|assigned to|performed by|worker|tech|engineer|crew|responsible person|labor code','assigned engineer|done by'),
'functional_location':('tplnr|func loc|floc|area|location code|building|plant section|location description','site location|plant area'),
'pm_task_id':('plan number|maintenance plan id|pm id|pm plan|maintenance plan|pm code|schedule id|task list|job plan|maintenance item','maintenance plan number|pm plan id'),
}
# A second, export-style held-out set written as headers appear in real exports (CamelCase,
# underscores, abbreviations). Used only for evaluation, never for fitting or thresholds.
EXPORT_TEST_WORK_ORDERS={
'work_order_id':'WorkOrderNum|WO_Num|JobRefNo','equipment_id':'AssetNo|Equip_ID|MachineTagNo','maintenance_type':'WOType|Maint_Type|WorkTypeCode',
'description':'ProblemDesc|Job_Description_Text|WorkDetails','status':'WOStatus|Status_Code_Current|JobStatusDesc','priority':'Priority_Cd|WO_Prio|UrgencyLevel',
'start_date':'ReportDateTime|Reported_DateTime|CreatedOnDate','completion_date':'CompletionDateTime|Actual_Finish_Date|ClosedOnDate','failure_mode':'FailureCodeDesc|ProblemCd|SymptomType',
'root_cause':'Cause_Cd|Root_Cause_Desc|FailureCauseText','corrective_action':'RemedyDesc|Action_Taken_Text|RepairActionCode','downtime_hours':'Downtime_Hours_Lost|Total_Downtime|DownTimeMinutes',
'cost_labor':'LabourCostAmt|Labor_Cost_Actual|ActualLabourCost','cost_materials':'MaterialCostAmt|Parts_Cost_Actual|SparesCostTotal','cost_total':'Total_Cost_Amt|WO_Total_Cost|ActualTotalCost',
'technician':'AssignedTech|Lead_Craft|Technician_Full_Name','functional_location':'FuncLocation|Location_Code_Path|Site_Area_Name','pm_task_id':'PM_Ref_No|PM_Schedule_No|MaintPlanID',
}

def corpus():
 rows=[]
 for dataset,fields in LABELS.items():
  for target,groups in fields.items():
   for split,group in zip(('train','development','test'),groups):
    for header in group.split('|'):rows.append({'dataset':dataset,'target':target,'header':header,'split':split})
 # Genuine ambiguous/unrelated headers have an independent expected abstention.
 for dataset in LABELS:
  for header in ['number','date','value','notes']:rows.append({'dataset':dataset,'target':None,'header':header,'split':'test'})
 for target,(train,development)in EXTRA_WORK_ORDERS.items():
  for split,group in (('train',train),('development',development)):
   for header in group.split('|'):rows.append({'dataset':'work-orders','target':target,'header':header,'split':split})
 for target,group in EXPORT_TEST_WORK_ORDERS.items():
  for header in group.split('|'):rows.append({'dataset':'work-orders','target':target,'header':header,'split':'export-test'})
 for dataset in LABELS:
  sets={split:{canonical(r['header'])for r in rows if r['dataset']==dataset and r['split']==split}for split in ['train','development','test','export-test']}
  pairs=[(a,b)for i,a in enumerate(sets)for b in list(sets)[i+1:]]
  leaks={(a,b):sets[a]&sets[b]for a,b in pairs if sets[a]&sets[b]}
  assert not leaks,(dataset,'header leakage',leaks)
 return rows

def train():
 rows=corpus();contracts=json.loads((ROOT/'contracts.json').read_text())
 doc={'version':MODEL_VERSION,'corpus_sha256':fingerprint(rows),'contract_sha256':fingerprint(contracts),'datasets':{},'split_policy':'Disjoint normalised headers within each dataset. Fit on training only; thresholds selected using development only. Test labels excluded.'}
 for dataset in LABELS:
  allowed={c['key']for c in contracts['datasets'][dataset]['columns']};assert allowed==set(LABELS[dataset])
  subset=[r for r in rows if r['dataset']==dataset and r['split']=='train'];dev=[r for r in rows if r['dataset']==dataset and r['split']=='development'];model=fit(subset)
  candidates=[]
  for threshold in [.12,.15,.18,.24,.30,.36,.42,.48,.54]:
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
