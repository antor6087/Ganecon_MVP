"""Trained character TF-IDF nearest-centroid model. Standard library only.

The score is cosine similarity, not a calibrated probability. No lookup table of
aliases is consulted at prediction time. Abstention thresholds are selected on
development labels; held-out labels never enter fit() or threshold selection.
"""
from collections import Counter,defaultdict
import hashlib,json,math,re
from pathlib import Path

MODEL_VERSION='tfidf-centroid-1.0'
AMBIGUOUS={'id','number','code','type','date','time','duration','value','name','notes','reference','description text'}

def canonical(value):
 value=re.sub(r'([a-z])([A-Z])',r'\1 \2',value)
 return ' '.join(re.findall(r'[a-z0-9]+',value.lower()))

def features(header):
 s=canonical(header);out=Counter()
 for word in s.split():out['w:'+word]+=3
 padded='^'+s+'$'
 for n in (3,4):
  for i in range(max(0,len(padded)-n+1)):out[f'c{n}:'+padded[i:i+n]]+=1
 return out

def unit_vector(values):
 norm=math.sqrt(sum(v*v for v in values.values()))
 return {k:v/norm for k,v in values.items()}if norm else{}

def fit(rows):
 docfreq=Counter();docs=[]
 for row in rows:
  counts=features(row['header']);docfreq.update(counts.keys());docs.append((row['target'],counts))
 idf={key:math.log((1+len(rows))/(1+count))+1 for key,count in sorted(docfreq.items())}
 by_class=defaultdict(list)
 for target,counts in docs:by_class[target].append(unit_vector({k:(1+math.log(v))*idf[k]for k,v in counts.items()}))
 centroids={}
 for label,vectors in sorted(by_class.items()):
  merged=defaultdict(float)
  for vector in vectors:
   for key,value in vector.items():merged[key]+=value/len(vectors)
  centroids[label]=unit_vector(dict(merged))
 return {'idf':idf,'centroids':centroids,'training_rows':len(rows),'classes':len(centroids)}

def rank(model,header):
 counts=features(header);vector=unit_vector({k:(1+math.log(v))*model['idf'][k]for k,v in counts.items()if k in model['idf']})
 scores=[(label,sum(v*model['centroids'][label].get(k,0)for k,v in vector.items()))for label in model['centroids']]
 return sorted(scores,key=lambda x:(-x[1],x[0]))

def predict(model,header,threshold=.25,margin=.04):
 scores=rank(model,header);label,score=scores[0];gap=score-(scores[1][1]if len(scores)>1 else 0)
 accepted=canonical(header)not in AMBIGUOUS and score>=threshold and gap>=margin
 return {'target':label if accepted else None,'score':round(score,4),'margin':round(gap,4),'alternatives':[{'target':k,'score':round(v,4)}for k,v in scores[:3]],'reason':'Trained header similarity; confirm against sample values.'if accepted else'Ambiguous or weak header match. Choose a field manually or ignore.'}

def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

class Mapper:
 def __init__(self,path):
  self.document=json.loads(Path(path).read_text(encoding='utf-8'));self.hash=fingerprint(self.document)
 def suggest(self,kind,header):
  entry=self.document['datasets'][kind]
  return predict(entry['model'],header,entry['threshold'],entry['margin'])
 @property
 def metadata(self):
  return {'version':MODEL_VERSION,'sha256':self.hash,'algorithm':'Character TF-IDF nearest centroid','score_meaning':'Cosine similarity, not a calibrated probability or measured accuracy.','training':{k:{'rows':v['model']['training_rows'],'classes':v['model']['classes'],'threshold':v['threshold'],'margin':v['margin']}for k,v in self.document['datasets'].items()},'labels':'Prototype-authored synthetic header labels; no external domain adjudication.','limits':['English header examples only.','Headers cannot establish the meaning of a value or a date.','All mappings require human review.','This model predicts schema fields, not asset failures.']}
