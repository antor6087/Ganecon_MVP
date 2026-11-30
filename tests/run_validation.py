"""Execute functional tests and held-out model evaluation; retain actual evidence."""
from pathlib import Path
import sys,json,unittest,io,time,statistics,math,platform,hashlib
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from core import Store,parse_csv,evaluate,validate_mapping
from mapping_model import Mapper,fingerprint
from train_model import corpus

def wilson(k,n):
 if not n:return None
 z=1.96;p=k/n;den=1+z*z/n;centre=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
 return [centre-half,centre+half]

def run():
 evidence=ROOT/'evidence';evidence.mkdir(exist_ok=True)
 stream=io.StringIO();suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'),pattern='test_*.py');started=time.perf_counter();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);functional_seconds=time.perf_counter()-started
 (evidence/'functional-tests.txt').write_text(stream.getvalue(),encoding='utf-8')
 mapper=Mapper(ROOT/'model.json');labels=corpus();metrics={};predictions=[];latencies=[]
 for dataset,split,name in [(d,'test',d)for d in mapper.document['datasets']]+[('work-orders','export-test','work-orders (export-style headers)')]:
  cases=[r for r in labels if r['dataset']==dataset and r['split']==split];accepted=correct=abstained=correct_abstention=0
  for row in cases:
   t=time.perf_counter();prediction=mapper.suggest(dataset,row['header']);latencies.append((time.perf_counter()-t)*1000)
   p=prediction['target'];accepted+=p is not None;correct+=p is not None and p==row['target'];abstained+=p is None;correct_abstention+=p is None and row['target']is None
   predictions.append({**row,'predicted':p,'score':prediction['score'],'correct_decision':p==row['target']})
  valid=sum(r['target']is not None for r in cases)
  metrics[name]={'cases':len(cases),'non_ambiguous_cases':valid,'suggestions':accepted,'correct_suggestions':correct,'incorrect_suggestions':accepted-correct,'abstentions':abstained,'correct_ambiguous_abstentions':correct_abstention,'precision':correct/accepted if accepted else 0,'precision_wilson_95':wilson(correct,accepted),'coverage':accepted/len(cases),'recall_non_ambiguous':correct/valid,'overall_correct_decisions':correct+correct_abstention,'proposed_95_percent_precision_gate_met':accepted>0 and correct/accepted>=.95}
 # Fixed model and input: check repeatability on the complete held-out set, not one hand-picked example.
 replay_equal=True
 for _ in range(20):
  replay_equal &= all(mapper.suggest(r['dataset'],r['header'])['target']==r['predicted']for r in predictions)
 # Computation-only data-path timing. Explicitly excludes SQLite/network/UI; no end-to-end claim.
 headers=['Ticket Number','Machine Tag','Work Type','Completion Status','Reported Date','Actual Finish','Outage Duration','Total Cost']
 text=','.join(headers)+'\n'+'\n'.join(f'PERF-{i},P-101,CM,COMP,2026-01-01T08:00:00Z,2026-01-01T10:00:00Z,120min,100'for i in range(10000))
 targets=['work_order_id','equipment_id','maintenance_type','status','start_date','completion_date','downtime_hours','cost_total'];decisions=[{'source':s,'target':t,'approved':True,'unit':'embedded'}for s,t in zip(headers,targets)];policy={'time_origin':'reported','currency':'AUD'};path_times=[];row_checks=[]
 for _ in range(20):
  t=time.perf_counter();h,rows=parse_csv(text);d=validate_mapping('work-orders',h,decisions,policy);v=evaluate('work-orders',h,rows,d,policy,{('assets','P-101'):{'row_hash':'fixture','upload_id':'fixture'}});path_times.append(time.perf_counter()-t);row_checks.append(v['ledger']['accepted']==10000 and v['analytics']['mean_restore_hours']==2)
 report={'executed_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),'environment':{'python':platform.python_version(),'os':platform.system(),'machine':platform.machine()},'scope':'Local synthetic tests only. Authenticated staging, live Azure inference, field data and stakeholder acceptance were not tested.','model_sha256':mapper.hash,'corpus_sha256':fingerprint(labels),'split_counts':{s:sum(r['split']==s for r in labels)for s in ['train','development','test','export-test']},'functional_tests':{'run':result.testsRun,'passed':result.testsRun-len(result.failures)-len(result.errors)-len(result.skipped),'failed':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'seconds':functional_seconds,'successful':result.wasSuccessful()},'model_metrics':metrics,'model_inference_latency_ms':{'n':len(latencies),'median':statistics.median(latencies),'p95':sorted(latencies)[math.ceil(.95*len(latencies))-1]},'consistency':{'model_replays':20,'held_out_cases_per_replay':len(predictions),'identical':bool(replay_equal)},'performance':{'scope':'CSV parse, reviewed-contract check and normalisation/analytics in process; excludes HTTP, SQLite commit and UI','rows_per_run':10000,'runs':20,'median_seconds':statistics.median(path_times),'p95_seconds':sorted(path_times)[18],'all_row_and_arithmetic_checks_passed':all(row_checks),'timings_seconds':path_times},'sample_reference_answers':{'maintenance':{'accepted':5,'restore_mttr_hours':4,'qualifying_records':3,'recorded_downtime_hours':13,'total_cost_aud':1900},'quality_challenge_after_assets':{'accepted':3,'rejected':4,'duplicate':1,'blank':0,'parsed':8,'restore_mttr_hours':4}},'limitations':['Labels are authored for this prototype, not independently adjudicated.','Precision gates describe this synthetic held-out set only.','The similarity score is not a probability.','Browser UI checks are recorded separately.','No future-failure prediction or statistical lifetime estimator is implemented.']}
 report['implementation_file_hashes']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in ['app.py','core.py','mapping_model.py','contracts.json','model.json','train_model.py','model_corpus.json','static/index.html','static/app.js','static/style.css','tests/test_mvp.py','tests/test_formats.py','tests/test_review.py','tests/test_links.py','tests/test_model_coverage.py','tests/test_excel.py','tests/test_client_files.py','tests/test_job_plans.py','tests/test_pm_schedules.py']}
 (evidence/'validation_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');(evidence/'held_out_predictions.json').write_text(json.dumps(predictions,indent=2),encoding='utf-8')
 print(json.dumps({'functional':report['functional_tests'],'model':metrics,'performance_p95_seconds':report['performance']['p95_seconds'],'consistent':bool(replay_equal)},indent=2))
 if not result.wasSuccessful()or not all(row_checks)or not replay_equal:sys.exit(1)

if __name__=='__main__':run()
