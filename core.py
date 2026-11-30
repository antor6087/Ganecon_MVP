"""Dependable local ingestion with explicit review, units and transactional provenance."""
from pathlib import Path
from collections import Counter,defaultdict
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta,date
import base64,binascii,csv,hashlib,io,json,math,posixpath,re,sqlite3,time,uuid,zipfile
import xml.etree.ElementTree as ET
from mapping_model import Mapper,fingerprint

ROOT=Path(__file__).resolve().parent
CONTRACT=json.loads((ROOT/'contracts.json').read_text(encoding='utf-8'))
SCHEMA_VERSION=CONTRACT['version']+'-'+fingerprint(CONTRACT)[:12]
UNIT_VERSION='explicit-duration-1.0'
CALC_VERSION='reviewed-time-summary-1.0'
MAX_BYTES=2*1024*1024;MAX_ROWS=20000;MAX_COLUMNS=64;MAX_CELL=15000
DURATION_FIELDS={'downtime_hours','operating_hours','mtbf_hours','estimated_hours'}
COST_FIELDS={'cost_labor','cost_materials','cost_total','cost_per_execution','labor_cost','parts_cost','service_cost'}
FREQUENCY_UNITS={'DAY':'DAYS','DAYS':'DAYS','D':'DAYS','WEEK':'WEEKS','WEEKS':'WEEKS','W':'WEEKS','WK':'WEEKS','WKS':'WEEKS','MONTH':'MONTHS','MONTHS':'MONTHS','M':'MONTHS','MTH':'MONTHS','MTHS':'MONTHS','YEAR':'YEARS','YEARS':'YEARS','Y':'YEARS','YR':'YEARS','YRS':'YEARS'}
PER_YEAR={'DAYS':365.25,'WEEKS':365.25/7,'MONTHS':12,'YEARS':1}
UNITS={'h':1,'hr':1,'hrs':1,'hour':1,'hours':1,'min':1/60,'mins':1/60,'minute':1/60,'minutes':1/60,'s':1/3600,'sec':1/3600,'secs':1/3600,'second':1/3600,'seconds':1/3600}

class Problem(Exception):
 def __init__(self,message,status=422,details=None):super().__init__(message);self.message=message;self.status=status;self.details=details or[]

def key_fields(kind):
 d=CONTRACT['datasets'][kind];return d.get('key_fields')or[d['key']]
def record_key(kind,data):
 parts=[data.get(f)for f in key_fields(kind)]
 return None if any(v is None or v==''for v in parts)else'|'.join(str(v)for v in parts)

def utcnow():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def finite_number(value):
 s=str(value).strip()
 if not re.fullmatch(r'[+]?\d+(?:\.\d+)?|[+]?\.\d+',s):raise ValueError('Use a non-negative plain number; symbols, commas and text are not accepted.')
 n=float(s)
 if not math.isfinite(n)or n>1e12:raise ValueError('Number is outside the supported range.')
 return n

def duration_hours(value,declared='embedded'):
 s=str(value).strip();match=re.fullmatch(r'([+]?\d+(?:\.\d+)?|[+]?\.\d+)\s*([A-Za-z]+)?',s)
 if not match:raise ValueError('Use a non-negative duration such as 120min or 2h; ambiguous text is refused.')
 n=finite_number(match[1]);suffix=(match[2]or'').lower()
 if declared not in {'embedded','h','min','s'}:raise ValueError('Unsupported source-unit decision.')
 if suffix:
  if suffix not in UNITS:raise ValueError('Unknown duration unit: '+suffix)
  if declared!='embedded'and UNITS[suffix]!=UNITS[declared]:raise ValueError('Cell unit conflicts with the reviewed source unit. Use embedded units for a mixed-unit column.')
  factor=UNITS[suffix];source_unit=suffix
 else:
  if declared=='embedded':raise ValueError('Bare duration needs an explicit source unit (hours, minutes or seconds).')
  factor=UNITS[declared];source_unit=declared
 out=n*factor
 if out>1e9:raise ValueError('Duration is outside the supported range.')
 return out,{'rule_version':UNIT_VERSION,'original':value,'source_unit':source_unit,'target_unit':'h','factor':factor,'converted':out}

def timestamp(value):
 s=str(value).strip()
 if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})',s):raise ValueError('Use ISO 8601 with a timezone, e.g. 2026-01-01T08:00:00Z. Ambiguous local dates are refused.')
 try:dt=datetime.fromisoformat(s.replace('Z','+00:00'))
 except ValueError:raise ValueError('Invalid calendar date/time.')
 return dt.astimezone(timezone.utc).isoformat().replace('+00:00','Z')

# Reviewed source formats. Nothing here is guessed from the data: the reviewer
# declares the format once per import and every conversion is recorded.
FORMAT_VERSION='reviewed-format-1.0'
DATE_FORMATS={'iso','DMY','MDY','YMD'}
TEXT_REPAIRS={'none','macroman'}
DATE_ONLY={'refuse','midnight'}
# Mac Roman punctuation bytes that were later read as Latin-1/Windows-1252. Only punctuation is
# repaired; accented letters are left alone because they can be genuine.
MACROMAN_REPAIR={'\u00ca':' ','\u00d5':'\u2019','\u00d4':'\u2018','\u00d2':'\u201c','\u00d3':'\u201d','\u00d0':'\u2013','\u00d1':'\u2014','\u00a5':'\u2022'}
COST_FORMATS={'plain','grouped'}
CURRENCY_SYMBOLS={'AUD':('$','A$','AU$'),'USD':('$','US$'),'EUR':('€',),'GBP':('£',)}
MONTHS={name:i for i,names in enumerate([('jan','january'),('feb','february'),('mar','march'),('apr','april'),('may',),('jun','june'),('jul','july'),('aug','august'),('sep','sept','september'),('oct','october'),('nov','november'),('dec','december')],1)for name in names}
OFFSET_RE=r'Z|[+-](?:0\d|1[0-4]):[0-5]\d'
TIME_RE=r'(?:(?:[ T]|,\s*)(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?(?:\s*([AaPp][Mm]))?)?\s*('+OFFSET_RE+r')?'

def cost_amount(value,fmt='plain',currency=''):
 """Plain numbers by default; '$1,200.50'-style values only after the reviewer declares the grouped format."""
 s=str(value).strip()
 if fmt=='plain':return finite_number(s),None
 if fmt!='grouped':raise ValueError('Unsupported cost format decision.')
 m=re.fullmatch(r'(?:([A-Z]{3})\s*)?([A-Z]{0,2}\$|€|£)?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s*([A-Z]{3})?',s)
 if not m:raise ValueError('Use a non-negative amount such as 1200, 1,200.50 or $1,200. Negative, bracketed, European-decimal or text amounts are refused.')
 prefix,symbol,amount,suffix=m.groups()
 if prefix and suffix:raise ValueError('Give the currency code once.')
 code=prefix or suffix
 if code and code!=currency:raise ValueError(f'Cell currency {code} conflicts with the reviewed currency {currency}.')
 if symbol and symbol not in CURRENCY_SYMBOLS.get(currency,()):raise ValueError(f'Currency symbol {symbol} does not match the reviewed currency {currency}.')
 out=finite_number(amount.replace(',',''))
 if s==amount:return out,None
 return out,{'rule':FORMAT_VERSION+':cost-grouped','original':value,'converted':out,'currency':currency}

def reviewed_datetime(value,fmt,offset,with_time,date_only=False):
 """Parse a date written in the reviewer-declared order. Two-digit years and unspecified local times are refused."""
 s=str(value).strip()
 m=re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})'+TIME_RE,s)
 if m:y,mo,d=m[1],m[2],m[3]
 else:
  m=re.fullmatch(r'(\d{1,4})([/.-])(\d{1,2})\2(\d{1,4})'+TIME_RE,s)
  if m:
   a,b,c=m[1],m[3],m[4]
   if fmt=='DMY':d,mo,y=a,b,c
   elif fmt=='MDY':mo,d,y=a,b,c
   else:y,mo,d=a,b,c
   if fmt=='iso':raise ValueError('Ambiguous local date. Declare the source date format (day/month or month/day) in review settings.')
   if len(y)!=4 or len(d)>2:raise ValueError(f'Value does not match the reviewed {fmt} date order or uses a two-digit year.')
  else:
   if fmt=='iso':raise ValueError('Use an unambiguous ISO date, or declare the source date format in review settings.')
   m=re.fullmatch(r'(\d{1,2})[ -]([A-Za-z]{3,9})\.?[ -](\d{4})'+TIME_RE,s)
   if m:d,month,y=m[1],m[2],m[3]
   else:
    m=re.fullmatch(r'([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})'+TIME_RE,s)
    if not m:raise ValueError(f'Value is not a date in the reviewed {fmt} format.')
    month,d,y=m[1],m[2],m[3]
   if month.lower()not in MONTHS:raise ValueError('Unknown month name: '+month)
   mo=MONTHS[month.lower()]
 hh,mm,ss,frac,ampm,tz=m.groups()[-6:]
 if not with_time:
  if hh is not None or tz:raise ValueError('This is a date-only field; remove the time of day.')
  try:return date(int(y),int(mo),int(d)).isoformat()
  except ValueError:raise ValueError('Invalid calendar date.')
 if hh is None and tz:raise ValueError('A timezone without a time of day is not a valid timestamp.')
 if hh is None and not date_only:raise ValueError('A time of day is required. If the source has dates only, declare "dates have no time" in review settings.')
 if hh is None:hh,mm='0','0'
 hour=int(hh)
 if ampm:
  if not 1<=hour<=12:raise ValueError('12-hour times must use hours 1–12.')
  hour=hour%12+(12 if ampm.lower()=='pm'else 0)
 tz=tz or offset
 if not tz:raise ValueError('Local time has no timezone. Declare the source UTC offset in review settings.')
 zone=timezone.utc if tz=='Z'else timezone((1 if tz[0]=='+'else-1)*timedelta(hours=int(tz[1:3]),minutes=int(tz[4:6])))
 try:dt=datetime(int(y),int(mo),int(d),hour,int(mm),int(ss or 0),int((frac or'0').ljust(6,'0')),tzinfo=zone)
 except ValueError:raise ValueError('Invalid calendar date/time.')
 return dt.astimezone(timezone.utc).isoformat().replace('+00:00','Z')

XLSX_VERSION='xlsx-first-sheet-1.0'
XLSX_NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships','pr':'http://schemas.openxmlformats.org/package/2006/relationships'}
BUILTIN_DATE_FORMATS={14,15,16,17,18,19,20,21,22,45,46,47}

def _xml(archive,name):
 data=archive.read(name)
 if b'<!DOCTYPE'in data or b'<!ENTITY'in data:raise Problem('Excel file contains XML entity declarations, which are refused.')
 return ET.fromstring(data)

def xlsx_to_csv(payload):
 """Convert the first worksheet of an .xlsx file to CSV text. Cached formula values are used; formulas are not run.
 Date-formatted cells become ISO text without a timezone, so the reviewer still declares the UTC offset."""
 if not isinstance(payload,str):raise Problem('Excel content must be base64 text.')
 try:raw=base64.b64decode(payload,validate=True)
 except (binascii.Error,ValueError):raise Problem('Excel content is not valid base64.')
 if len(raw)>MAX_BYTES:raise Problem('Excel file exceeds the 2 MB prototype limit.',413)
 try:archive=zipfile.ZipFile(io.BytesIO(raw))
 except zipfile.BadZipFile:raise Problem('Not a valid .xlsx workbook. Legacy .xls files are not supported; save as .xlsx or CSV.')
 with archive:
  if sum(i.file_size for i in archive.infolist())>40*1024*1024:raise Problem('Excel workbook expands beyond the 40 MB prototype limit.',413)
  names=set(archive.namelist())
  if 'xl/workbook.xml'not in names:raise Problem('Not a valid .xlsx workbook (missing xl/workbook.xml).')
  try:
   book=_xml(archive,'xl/workbook.xml');sheets=book.findall('m:sheets/m:sheet',XLSX_NS)
   if not sheets:raise Problem('Excel workbook has no worksheets.')
   first=sheets[0];sheet_name=first.get('name');rel_id=first.get('{%s}id'%XLSX_NS['r'])
   rels=_xml(archive,'xl/_rels/workbook.xml.rels');target=next((r.get('Target')for r in rels.findall('pr:Relationship',XLSX_NS)if r.get('Id')==rel_id),None)
   if not target:raise Problem('Excel workbook does not link its first worksheet.')
   path=target.lstrip('/')if target.startswith('/')else posixpath.normpath(posixpath.join('xl',target))
   if path not in names:raise Problem('Excel worksheet part is missing.')
   date1904=(book.find('m:workbookPr',XLSX_NS)is not None and book.find('m:workbookPr',XLSX_NS).get('date1904')in('1','true'))
   shared=[]
   if 'xl/sharedStrings.xml'in names:
    shared=[''.join(t.text or''for t in si.iter('{%s}t'%XLSX_NS['m']))for si in _xml(archive,'xl/sharedStrings.xml').findall('m:si',XLSX_NS)]
   date_styles=set()
   if 'xl/styles.xml'in names:
    styles=_xml(archive,'xl/styles.xml');custom={int(f.get('numFmtId')):f.get('formatCode','')for f in styles.findall('m:numFmts/m:numFmt',XLSX_NS)}
    for i,xf in enumerate(styles.findall('m:cellXfs/m:xf',XLSX_NS)):
     fmt=int(xf.get('numFmtId','0'));code=re.sub(r'"[^"]*"|\[[^\]]*\]|\\.','',custom.get(fmt,'')).lower()
     if fmt in BUILTIN_DATE_FORMATS or fmt in custom and re.search(r'[dy]|m{3,}|h',code):date_styles.add(i)
   grid={};width=0
   for row in _xml(archive,path).iter('{%s}row'%XLSX_NS['m']):
    for cell in row.findall('m:c',XLSX_NS):
     ref=cell.get('r','');m=re.fullmatch(r'([A-Z]{1,3})(\d+)',ref)
     if not m:raise Problem('Excel cell without a cell reference is not supported.')
     col=0
     for ch in m[1]:col=col*26+ord(ch)-64
     r=int(m[2]);kind=cell.get('t','n');v=cell.find('m:v',XLSX_NS);value=v.text if v is not None and v.text is not None else''
     if kind=='s':value=shared[int(value)]if value else''
     elif kind=='inlineStr':value=''.join(t.text or''for t in cell.iter('{%s}t'%XLSX_NS['m']))
     elif kind=='b':value='TRUE'if value=='1'else'FALSE'if value else''
     elif kind=='n'and value:
      number=float(value)
      if int(cell.get('s','0'))in date_styles:
       moment=(datetime(1904,1,1)if date1904 else datetime(1899,12,30))+timedelta(days=number)
       moment=moment.replace(microsecond=0)+timedelta(seconds=round(moment.microsecond/1e6))
       value=moment.date().isoformat()if number==int(number)else moment.isoformat()
      else:value=str(int(number))if number.is_integer()and abs(number)<1e15 else repr(number)
     if r>MAX_ROWS+1 or col>MAX_COLUMNS:raise Problem('Excel sheet exceeds the 20,000-record or 64-column prototype limit.',413)
     if value!='':grid[(r,col)]=value;width=max(width,col)
  except (ET.ParseError,KeyError,ValueError,IndexError,OverflowError)as e:
   raise Problem('Excel workbook could not be read: '+type(e).__name__)
 if not grid:raise Problem('The first Excel worksheet is empty.')
 last=max(r for r,_ in grid);out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\n')
 for r in range(min(r for r,_ in grid),last+1):writer.writerow([grid.get((r,c),'')for c in range(1,width+1)])
 return out.getvalue(),{'source_format':'xlsx','converter':XLSX_VERSION,'sheet':sheet_name,'source_sha256':hashlib.sha256(raw).hexdigest(),'note':'First worksheet only. Cached formula results are used; formulas are not evaluated. Date cells become ISO text without a timezone.'}

def parse_csv(text):
 if not isinstance(text,str)or not text.strip():raise Problem('Choose a non-empty UTF-8 CSV file.')
 if len(text.encode('utf-8'))>MAX_BYTES:raise Problem('CSV exceeds the 2 MB prototype limit.',413)
 if '\x00'in text:raise Problem('NUL bytes are not allowed in CSV.')
 try:
  reader=csv.reader(io.StringIO(text.lstrip('\ufeff'),newline=None),strict=True);headers=next(reader)
  headers=[x.strip()for x in headers]
  if not 1<=len(headers)<=MAX_COLUMNS:raise Problem('CSV must have between 1 and 64 columns.')
  if any(not h or len(h)>200 for h in headers):raise Problem('Column names must be non-empty and at most 200 characters.')
  if len(set(h.casefold()for h in headers))!=len(headers):raise Problem('Duplicate column names are ambiguous. Give each source column a unique name.')
  rows=[]
  for i,values in enumerate(reader,2):
   if len(rows)>=MAX_ROWS:raise Problem('CSV exceeds the 20,000-record prototype limit.',413)
   if values and len(values)!=len(headers):raise Problem(f'CSV record {i} has {len(values)} values; expected {len(headers)}. Check quoting and separators.')
   if any(len(v)>MAX_CELL for v in values):raise Problem(f'CSV record {i} contains a cell longer than {MAX_CELL:,} characters.')
   rows.append({'record':i,'values':values,'blank':not values or all(not v.strip()for v in values)})
  if not any(not r['blank']for r in rows):raise Problem('CSV contains no data records.')
 except (csv.Error,StopIteration)as e:raise Problem('CSV could not be parsed: '+str(e))
 return headers,rows

def normalise(field,value,kind,unit,policy=None):
 if not value.strip():return None,None,None
 policy=policy or{};key=field['key'];typ=field['type'];warning=None;transform=None;s=value.strip()
 date_fmt=policy.get('date_format')or'iso';offset=policy.get('utc_offset')or''
 if len(s)>(field.get('max_length')or MAX_CELL):raise ValueError('Value exceeds the canonical field length limit.')
 if key in DURATION_FIELDS:
  out,transform=duration_hours(value,unit);return out,transform,None
 if key in COST_FIELDS:
  return (*cost_amount(s,policy.get('cost_format')or'plain',policy.get('currency')or''),None)
 if typ in {'number','integer'}:
  out=finite_number(s)
  if typ=='integer'and not out.is_integer():raise ValueError('An integer is required.')
  return int(out)if typ=='integer'else out,None,None
 if typ=='timestamp':
  date_only=policy.get('date_only')=='midnight'
  if date_fmt=='iso'and not offset:
   out=timestamp(s);return out,{'rule':'strict-iso-to-utc-1.0','original':value,'converted':out},None
  if date_fmt=='iso'and not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:'+OFFSET_RE+')?',s)and not(date_only and re.fullmatch(r'\d{4}-\d{2}-\d{2}',s)):raise ValueError('Use ISO 8601, e.g. 2026-01-01T08:00:00, or declare the source date format in review settings.')
  out=reviewed_datetime(s,date_fmt,offset,True,date_only);return out,{'rule':FORMAT_VERSION+':timestamp','date_format':date_fmt,'utc_offset':offset or None,'date_only_as_midnight':date_only or None,'original':value,'converted':out},None
 if typ=='date':
  if date_fmt!='iso':
   out=reviewed_datetime(s,date_fmt,offset,False);return out,{'rule':FORMAT_VERSION+':date','date_format':date_fmt,'original':value,'converted':out},None
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):raise ValueError('Use an unambiguous ISO date: YYYY-MM-DD.')
  try:out=date.fromisoformat(s).isoformat()
  except ValueError:raise ValueError('Invalid calendar date.')
  return out,None,None
 if typ=='maintenance_type':
  types={'CM':'CM','CORRECTIVE':'CM','CORRECTIVE MAINTENANCE':'CM','RM':'RM','REACTIVE':'RM','PM':'PM','PREVENTIVE':'PM','PREVENTATIVE':'PM','EM':'EM','EMERGENCY':'EM'}
  out=types.get(s.upper(),'UNKNOWN')
  if out=='UNKNOWN':warning='Unrecognised maintenance type is retained as UNKNOWN and excluded from restore/repair analysis.'
  return out,{'rule':'explicit-work-type-1.0','original':value,'converted':out},warning
 if typ=='status':
  if kind=='work-orders':
   done={'COMP','CLOSE','FINCOMP','COMPLETED','CLOSED'};opened={'INPRG','WAPPR','WMATL','PENDING','OPEN','IN PROGRESS','APPR','WSCH','WPLAN','HOLD','SCHEDULED'}
   out='COMPLETED'if s.upper()in done else'OPEN'if s.upper()in opened else'UNKNOWN'
   if out=='UNKNOWN':warning='Unrecognised completion status; excluded from completed-work analysis.'
  else:out=s.upper()
  return out,{'rule':'status-vocabulary-1.0','original':value,'converted':out},warning
 if typ=='frequency_unit':
  if s.upper()not in FREQUENCY_UNITS:raise ValueError('Supported frequency units are days, weeks, months or years.')
  out=FREQUENCY_UNITS[s.upper()];return out,({'rule':'frequency-unit-1.0','original':value,'converted':out}if out!=s else None),None
 if typ=='criticality':
  labels={'CRITICAL':5,'HIGH':4,'MEDIUM':3,'LOW':2,'VERY LOW':1,'A':5,'B':4,'C':3,'D':2,'E':1}
  if s.upper()in {'NON','NOT ASSESSED','UNASSESSED'}:return None,{'rule':'criticality-1-to-5-1.0','original':value,'converted':None,'meaning':'not assessed'},'Criticality not assessed; stored with no rating.'
  if s.upper()in labels:out=labels[s.upper()]
  elif s in {'1','2','3','4','5'}:out=int(s)
  else:raise ValueError('Supported criticality is 1–5, A–E or Critical/High/Medium/Low/Very low. Other scales need explicit design review.')
  return out,{'rule':'criticality-1-to-5-1.0','original':value,'converted':out},None
 if policy.get('text_repair')=='macroman'and any(c in MACROMAN_REPAIR for c in s):
  out=''.join(MACROMAN_REPAIR.get(c,c)for c in s);return out,{'rule':FORMAT_VERSION+':macroman-repair','original':value,'converted':out},None
 return s,None,None

def validate_mapping(kind,headers,decisions,policy):
 if kind not in CONTRACT['datasets']:raise Problem('Unsupported dataset.')
 if not isinstance(decisions,list)or len(decisions)!=len(headers):raise Problem('Review every source column, including ignored columns.')
 columns=CONTRACT['datasets'][kind]['columns'];allowed={f['key']:f for f in columns};seen=set();targets=set();normal=[];errors=[]
 for d in decisions:
  if not isinstance(d,dict):raise Problem('Invalid mapping decision.')
  source=d.get('source');target=d.get('target')or None;unit=d.get('unit','embedded')
  if source not in headers or source in seen:raise Problem('Mapping sources must match the original unique CSV headers.')
  seen.add(source)
  if d.get('approved')is not True:errors.append(f'Review and confirm: {source}')
  if target is not None and not isinstance(target,str):raise Problem('Mapping targets must be canonical field names or null.')
  if target is not None and target not in allowed:errors.append(f'{source}: target {target} is outside the canonical {kind} contract.')
  elif target is not None and allowed[target].get('derived'):errors.append(f'{source}: {target} is calculated by the app and cannot be mapped from the source.')
  if target in targets:errors.append(f'Multiple source columns map to {target}. Choose one; ignored columns still need review.')
  if target is not None:targets.add(target)
  if not isinstance(unit,str)or unit not in {'embedded','h','min','s'}:errors.append(f'{source}: unsupported unit decision.')
  normal.append({'source':source,'target':target,'unit':unit,'approved':d.get('approved')is True})
 if seen!=set(headers):errors.append('All original source columns must be reviewed.')
 for c in columns:
  if c['required']and c['key']not in targets:errors.append('Required field is not mapped: '+c['key'])
 if kind=='work-orders'and 'start_date'in targets and policy.get('time_origin')not in ('reported','actual_start'):errors.append('Confirm what start_date represents: reported time or actual work start.')
 if COST_FIELDS&targets and policy.get('currency')not in ('AUD','USD','EUR','GBP'):errors.append('Declare one currency for all cost fields: AUD, USD, EUR or GBP.')
 if policy.get('date_format','iso')not in DATE_FORMATS:errors.append('Choose a supported source date format: ISO, day/month/year, month/day/year or year/month/day.')
 if policy.get('utc_offset')and not re.fullmatch(OFFSET_RE,str(policy['utc_offset'])):errors.append('Declare the UTC offset as Z or ±HH:MM, e.g. +10:00.')
 if policy.get('date_only','refuse')not in DATE_ONLY:errors.append('Choose how to treat dates without a time: refuse, or read as midnight local time.')
 if policy.get('date_only')=='midnight'and not policy.get('utc_offset'):errors.append('Dates read as midnight need a declared UTC offset.')
 if policy.get('text_repair','none')not in TEXT_REPAIRS:errors.append('Choose a supported text repair: none or Mac export characters.')
 if policy.get('cost_format','plain')not in COST_FORMATS:errors.append('Choose a supported cost format: plain numbers or grouped/currency-symbol amounts.')
 if errors:raise Problem('Mapping review is incomplete.',details=errors)
 return sorted(normal,key=lambda x:headers.index(x['source']))

def calculate(rows,kind,policy):
 def observed_sum(field):
  values=[r[field]for r in rows if r.get(field)is not None]
  return sum(values)if values else None
 if kind=='assets':return {'version':CALC_VERSION,'asset_count':len(rows),'operating_hours_total':observed_sum('operating_hours'),'definition':'Sum of declared cumulative operating hours for imported assets; not fleet utilisation or MTBF.'}
 if kind=='pm-schedules':
  def annual(field):
   values=[r[field]*r['executions_per_year']for r in rows if r.get(field)is not None and r.get('executions_per_year')is not None]
   return (sum(values)if values else None),len(values)
  hours,hour_rows=annual('estimated_hours');cost,cost_rows=annual('cost_per_execution');crafts=Counter(r.get('assigned_craft')or'(none)'for r in rows)
  return {'version':CALC_VERSION,'schedules':len(rows),'executions_per_year':sum(r['executions_per_year']for r in rows if r.get('executions_per_year')),'planned_hours_per_year':hours,'hours_rows':hour_rows,'planned_cost_per_year':cost,'cost_rows':cost_rows,'currency':policy.get('currency')or None,'by_craft':[{'craft':k,'schedules':v}for k,v in crafts.most_common()],'definition':'Executions per year = units per year / frequency (e.g. every 26 weeks = 2.01 per year). Annual hours and cost multiply each schedule by its executions per year. Planned figures, not actual work.'}
 if kind=='job-plans':
  tasks=Counter(r['job_plan_id']for r in rows);sizes=sorted(tasks.values())
  return {'version':CALC_VERSION,'job_plans':len(tasks),'tasks':len(rows),'tasks_per_plan':{'min':sizes[0],'max':sizes[-1],'mean':sum(sizes)/len(sizes)}if sizes else None,'definition':'Counts of imported job-plan tasks in this file; no durations or costs are inferred.'}
 elapsed=[];excluded=Counter();by_asset=defaultdict(list)
 for r in rows:
  if r.get('maintenance_type')not in {'CM','RM'}:excluded['not_corrective']+=1;continue
  if r.get('status')!='COMPLETED':excluded['not_completed']+=1;continue
  if not r.get('start_date')or not r.get('completion_date'):excluded['missing_dates']+=1;continue
  hours=(datetime.fromisoformat(r['completion_date'].replace('Z','+00:00'))-datetime.fromisoformat(r['start_date'].replace('Z','+00:00'))).total_seconds()/3600
  if hours<=0:excluded['non_positive_interval']+=1;continue
  elapsed.append(hours);by_asset[r.get('equipment_id')or'(unassigned)'].append(hours)
 n=len(elapsed);origin=policy.get('time_origin');mean=sum(elapsed)/n if n else None
 return {'version':CALC_VERSION,'time_origin':origin,'measure':'Mean restore time (MTTR)'if origin=='reported'else'Mean repair duration'if origin=='actual_start'else'Unavailable — date meaning not reviewed','definition':'Mean completion_date minus reviewed start_date, over completed CM/RM records. Restore time requires start_date to mean reported time.','mean_restore_hours':mean if origin=='reported'else None,'mean_repair_hours':mean if origin=='actual_start'else None,'qualifying_records':n,'excluded':dict(excluded),'by_equipment':[{'equipment_id':k,'records':len(v),'mean_hours':sum(v)/len(v)}for k,v in sorted(by_asset.items())],'downtime_hours_total':observed_sum('downtime_hours'),'downtime_rows':sum(r.get('downtime_hours')is not None for r in rows),'cost_total':observed_sum('cost_total'),'cost_rows':sum(r.get('cost_total')is not None for r in rows),'currency':policy.get('currency')or None,'precision':'day (dates without times were read as midnight; same-day jobs show 0 h and are excluded as non-positive)'if policy.get('date_only')=='midnight'else'as supplied','warning':('Dates without times were read as midnight local time, so intervals are accurate only to the day and same-day jobs are excluded. 'if policy.get('date_only')=='midnight'else'')+'Small synthetic/local population; this arithmetic summary is not a predictive model, calibrated confidence score or validated estimate of future performance.'}

REVIEW_VERSION='reviewer-edits-1.0'

def check_review_edits(headers,rows,corrections,resolutions):
 """Validate reviewer cell corrections and conflict decisions before they are applied."""
 corrections=corrections or[];resolutions=resolutions or[]
 if not isinstance(corrections,list)or not isinstance(resolutions,list):raise Problem('Corrections and conflict decisions must be lists.')
 if len(corrections)>2000 or len(resolutions)>2000:raise Problem('Too many reviewer edits in one validation.')
 records={r['record']for r in rows if not r['blank']};seen=set();clean=[]
 for c in corrections:
  if not isinstance(c,dict)or type(c.get('record'))is not int or not isinstance(c.get('source'),str)or not isinstance(c.get('value'),str):raise Problem('Each correction needs a record number, source column and text value.')
  if c['record']not in records:raise Problem(f"Correction refers to record {c['record']}, which is not a data record in this file.")
  if c['source']not in headers:raise Problem(f"Correction refers to unknown column {c['source']}.")
  if len(c['value'])>MAX_CELL:raise Problem(f'A corrected value is longer than {MAX_CELL:,} characters.')
  if (c['record'],c['source'])in seen:raise Problem(f"Record {c['record']} column {c['source']} is corrected twice.")
  seen.add((c['record'],c['source']));clean.append({'record':c['record'],'source':c['source'],'value':c['value']})
 keys=set();decided=[]
 for r in resolutions:
  if not isinstance(r,dict)or not isinstance(r.get('key'),str)or not(r.get('keep')=='existing'or type(r.get('keep'))is int):raise Problem('Each conflict decision needs an identifier and the record to keep (a record number or "existing").')
  if r['key']in keys:raise Problem(f"Identifier {r['key']} has more than one conflict decision.")
  keys.add(r['key']);decided.append({'key':r['key'],'keep':r['keep']})
 return sorted(clean,key=lambda c:(c['record'],headers.index(c['source']))),sorted(decided,key=lambda r:r['key'])

def evaluate(kind,headers,rows,decisions,policy,existing,corrections=None,resolutions=None):
 fixes=defaultdict(dict)
 for c in corrections or[]:fixes[c['record']][c['source']]=c['value']
 decided={r['key']:r['keep']for r in resolutions or[]};used=set();queue=[]
 fields={f['key']:f for f in CONTRACT['datasets'][kind]['columns']};key=CONTRACT['datasets'][kind]['key'];index={h:i for i,h in enumerate(headers)};items=[];issues=[];asset_ids={k for (t,k)in existing if t=='assets'};job_plans={k.split('|')[0]for (t,k)in existing if t=='job-plans'}
 for raw in rows:
  if raw['blank']:items.append({'record':raw['record'],'status':'blank','data':None,'transforms':[],'raw':{}});continue
  data={f:None for f in fields};transforms=[];row_errors=[];raw_map=dict(zip(headers,raw['values']));row_warnings=[]
  values=list(raw['values'])
  for source,value in fixes.get(raw['record'],{}).items():
   transforms.append({'source':source,'rule':REVIEW_VERSION+':correction','original':raw_map[source],'corrected':value});values[index[source]]=value
  for d in decisions:
   if not d['target']:continue
   target=d['target'];value=values[index[d['source']]]
   try:
    out,transform,warning=normalise(fields[target],value,kind,d['unit'],policy);data[target]=out
    if transform:transforms.append({'source':d['source'],'target':target,**transform})
    if warning:row_warnings.append((target,warning))
   except ValueError as e:row_errors.append((target,str(e)))
  nk=record_key(kind,data)
  if nk is None:row_errors.append((key,'A natural-key identifier is required.'if len(key_fields(kind))==1 else'A complete identifier is required: '+' + '.join(key_fields(kind))+'.'))
  elif re.fullmatch(r'(grand\s+|sub\s*)?totals?',str(data[key]).strip(),re.I):row_errors.append((key,'Looks like a report total/footer row, not a record. Remove it or correct the identifier.'))
  for target,c in fields.items():
   if c['required']and data.get(target)in(None,'')and target not in key_fields(kind):row_errors.append((target,'Required value is missing.'))
  if kind=='work-orders':
   if data.get('start_date')and data.get('completion_date')and datetime.fromisoformat(data['completion_date'].replace('Z','+00:00'))<datetime.fromisoformat(data['start_date'].replace('Z','+00:00')):row_errors.append(('completion_date','Completion must not precede the reviewed start time.'))
   eq=data.get('equipment_id')
   if eq and asset_ids and eq not in asset_ids:row_errors.append(('equipment_id','Equipment does not exist in the local asset register.'))
   if not eq:row_warnings.append(('equipment_id','No equipment link; record remains unassigned.'))
   elif not asset_ids:row_warnings.append(('equipment_id','No asset register imported; equipment link is unverified.'))
   if data.get('maintenance_type')is None:row_warnings.append(('maintenance_type','Missing work type; excluded from corrective-work analysis.'))
   if data.get('status')is None:row_warnings.append(('status','Missing completion status; excluded from completed-work analysis.'))
   if data.get('cost_total')is None and data.get('cost_labor')is not None and data.get('cost_materials')is not None:
    data['cost_total']=data['cost_labor']+data['cost_materials'];transforms.append({'target':'cost_total','rule':'labor-plus-materials-1.0','converted':data['cost_total'],'basis':'Explicit components only; no ratio estimates.'})
  if kind=='pm-schedules':
   if data.get('frequency')is not None and data['frequency']<=0:row_errors.append(('frequency','Frequency must be greater than zero.'))
   elif data.get('frequency')and data.get('frequency_unit'):
    data['executions_per_year']=PER_YEAR[data['frequency_unit']]/data['frequency'];transforms.append({'target':'executions_per_year','rule':'frequency-per-year-1.0','converted':data['executions_per_year'],'basis':f"{PER_YEAR[data['frequency_unit']]:g} {data['frequency_unit'].lower()} per year / every {data['frequency']:g} {data['frequency_unit'].lower()}"})
   parts=[data.get(f)for f in ('labor_cost','parts_cost','service_cost')]
   if data.get('cost_per_execution')is None and any(v is not None for v in parts):
    data['cost_per_execution']=sum(v or 0 for v in parts);transforms.append({'target':'cost_per_execution','rule':'pm-cost-components-1.0','converted':data['cost_per_execution'],'basis':'Sum of supplied labour, parts and service costs.'})
   elif data.get('cost_per_execution')is not None and any(v is not None for v in parts)and abs(data['cost_per_execution']-sum(v or 0 for v in parts))>0.01:row_warnings.append(('cost_per_execution','Cost per execution differs from labour + parts + service.'))
   eq=data.get('equipment_id')
   if eq and asset_ids and eq not in asset_ids:row_warnings.append(('equipment_id','Equipment is not in the local asset register.'))
   if data.get('job_plan_id')and job_plans and data['job_plan_id']not in job_plans:row_warnings.append(('job_plan_id','Job plan is not in the imported job plans.'))
  for target,msg in row_errors:issues.append({'record':raw['record'],'severity':'error','field':target,'message':msg})
  for target,msg in row_warnings:issues.append({'record':raw['record'],'severity':'warning','field':target,'message':msg})
  items.append({'record':raw['record'],'status':'rejected'if row_errors else'accepted','data':data,'row_hash':fingerprint(data),'transforms':transforms,'raw':raw_map,'key':nk})
 # Classify whole conflicting groups; never choose the first conflicting record silently.
 groups=defaultdict(list)
 for item in items:
  if item['status']=='accepted':groups[item['key']].append(item)
 for natural_key,group in groups.items():
  hashes={r['row_hash']for r in group};old=existing.get((kind,natural_key))
  if len(hashes)>1 or old is not None and any(h!=old['row_hash']for h in hashes):
   keep=decided.get(natural_key);records=[i['record']for i in group]
   if keep=='existing'and old is not None or keep in records:
    used.add(natural_key);kept=None if keep=='existing'else next(i for i in group if i['record']==keep)
    for item in group:
     if kept is None or item['row_hash']!=kept['row_hash']:item['status']='rejected';issues.append({'record':item['record'],'severity':'info','field':key,'message':'Not imported: the reviewer kept '+('the existing record.'if kept is None else f"record {kept['record']} for this identifier.")})
     elif item is not kept or old is not None and kept['row_hash']==old['row_hash']:item['status']='duplicate';issues.append({'record':item['record'],'severity':'info','field':key,'message':'Exact canonical duplicate of the kept record; excluded from inserts.'})
     elif old is not None:item['replaces']=old['row_hash'];issues.append({'record':item['record'],'severity':'warning','field':key,'message':'Reviewer chose this record to replace the existing one. The previous version is archived, not deleted.'})
   else:
    queue.append({'key':natural_key,'existing':json.loads(old['data'])if old is not None and old.get('data')else None,'candidates':[{'record':i['record'],'data':i['data']}for i in group]})
    for item in group:item['status']='rejected';issues.append({'record':item['record'],'severity':'error','field':key,'message':'Conflicting records share this identifier. Choose which record to keep in the review queue, or correct the identifier. Existing values are never silently overwritten.'})
  else:
   for j,item in enumerate(group):
    if old is not None or j>0:item['status']='duplicate';issues.append({'record':item['record'],'severity':'info','field':key,'message':'Exact canonical duplicate; excluded from inserts.'})
 unused=sorted(set(decided)-used)
 if unused:raise Problem('Conflict decisions do not match a current conflict: '+', '.join(unused)+'. Validate again without them.')
 ledger={status:sum(i['status']==status for i in items)for status in ['accepted','rejected','duplicate','blank']};ledger['parsed']=len(rows)
 assert ledger['parsed']==sum(ledger[k]for k in ['accepted','rejected','duplicate','blank'])
 accepted=[i['data']for i in items if i['status']=='accepted']
 return {'ledger':ledger,'issues':issues,'rows':items,'analytics':calculate(accepted,kind,policy),'asset_links_verified':bool(asset_ids)if kind=='work-orders'else None,'review_queue':queue}

def csv_export(rows,columns):
 out=io.StringIO(newline='');writer=csv.writer(out);writer.writerow(columns)
 def safe(v):
  if v is None:return''
  if isinstance(v,(int,float)):return v
  s=str(v)
  return "'"+s if s.lstrip().startswith(('=','+','-','@','\t','\r'))else s
 for row in rows:writer.writerow([safe(row.get(c,''))for c in columns])
 return out.getvalue()

class Store:
 def __init__(self,data_dir,model_path=None,fault_hook=None):
  self.dir=Path(data_dir);self.dir.mkdir(parents=True,exist_ok=True);self.path=self.dir/'workspace.sqlite3';self.mapper=Mapper(model_path or ROOT/'model.json');self.fault_hook=fault_hook
  if self.mapper.document['contract_sha256']!=fingerprint(CONTRACT):raise RuntimeError('Model/contract version mismatch. Rebuild model.json using train_model.py.')
  with self.connect()as db:
   db.executescript('''PRAGMA journal_mode=WAL;
   CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY,created REAL NOT NULL,payload TEXT NOT NULL);
   CREATE TABLE IF NOT EXISTS validations(id TEXT PRIMARY KEY,preview_id TEXT NOT NULL,created REAL NOT NULL,request TEXT NOT NULL,state_hash TEXT NOT NULL,result TEXT NOT NULL,committed TEXT);
   CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY,created TEXT NOT NULL,kind TEXT NOT NULL,filename TEXT NOT NULL,raw_text TEXT NOT NULL,provenance TEXT NOT NULL,ledger TEXT NOT NULL,result TEXT NOT NULL);
   CREATE TABLE IF NOT EXISTS records(kind TEXT NOT NULL,natural_key TEXT NOT NULL,row_hash TEXT NOT NULL,data TEXT NOT NULL,upload_id TEXT NOT NULL,source_record INTEGER NOT NULL,raw TEXT NOT NULL,transforms TEXT NOT NULL,PRIMARY KEY(kind,natural_key),FOREIGN KEY(upload_id)REFERENCES uploads(id));
   CREATE TABLE IF NOT EXISTS record_history(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,natural_key TEXT NOT NULL,row_hash TEXT NOT NULL,data TEXT NOT NULL,upload_id TEXT NOT NULL,source_record INTEGER NOT NULL,raw TEXT NOT NULL,transforms TEXT NOT NULL,replaced_by TEXT NOT NULL,replaced_at TEXT NOT NULL,FOREIGN KEY(replaced_by)REFERENCES uploads(id));
   CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,created TEXT NOT NULL,upload_id TEXT NOT NULL,event_type TEXT NOT NULL,FOREIGN KEY(upload_id)REFERENCES uploads(id));''')
 @contextmanager
 def connect(self):
  db=sqlite3.connect(self.path,timeout=15);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
  try:yield db;db.commit()
  except BaseException:db.rollback();raise
  finally:db.close()
 def state(self,db):
  return {(r['kind'],r['natural_key']):dict(r)for r in db.execute('SELECT kind,natural_key,row_hash,upload_id,data FROM records ORDER BY kind,natural_key')}
 def state_hash(self,db):return fingerprint([dict(r)for r in db.execute('SELECT kind,natural_key,row_hash,upload_id FROM records ORDER BY kind,natural_key')])
 def preview(self,kind,filename,text,xlsx_base64=None):
  if not isinstance(kind,str)or kind not in CONTRACT['datasets']:raise Problem('Choose a supported dataset: '+', '.join(CONTRACT['datasets'])+'.')
  source={'source_format':'csv'}
  if xlsx_base64 is not None:text,source=xlsx_to_csv(xlsx_base64)
  headers,rows=parse_csv(text);identifier=str(uuid.uuid4());suggestions=[]
  allowed={f['key']for f in CONTRACT['datasets'][kind]['columns']if not f.get('derived')}
  for i,header in enumerate(headers):
   suggestion=self.mapper.suggest(kind,header)
   if suggestion['target']not in allowed:suggestion['target']=None
   suggestions.append({'source':header,'samples':[r['values'][i]for r in rows if not r['blank']][:3],**suggestion})
  filename=str(filename or'upload.csv').replace('\\','/').rsplit('/',1)[-1][:120]
  payload={'id':identifier,'kind':kind,'filename':filename,'text':text,'headers':headers,'rows':rows,'content_sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),'suggestions':suggestions,'source':source}
  with self.connect()as db:
   db.execute('DELETE FROM previews WHERE created < ?',(time.time()-3600,));db.execute('DELETE FROM validations WHERE created < ? AND committed IS NULL',(time.time()-3600,))
   db.execute('INSERT INTO previews VALUES(?,?,?)',(identifier,time.time(),json.dumps(payload)))
  return {k:v for k,v in payload.items()if k not in {'text','rows'}}|{'row_count':len(rows),'schema_version':SCHEMA_VERSION,'model':self.mapper.metadata}
 def _get_preview(self,db,identifier):
  p=db.execute('SELECT * FROM previews WHERE id=?',(identifier,)).fetchone()
  if not p or p['created']<time.time()-3600:raise Problem('Upload preview has expired. Preview the source file again.',410)
  return json.loads(p['payload'])
 def validate(self,request):
  policy=request.get('policy')or{}
  if not isinstance(policy,dict):raise Problem('Invalid review policy.')
  policy={'currency':policy.get('currency',''),'time_origin':policy.get('time_origin',''),'date_format':policy.get('date_format')or'iso','utc_offset':policy.get('utc_offset')or'','cost_format':policy.get('cost_format')or'plain','text_repair':policy.get('text_repair')or'none','date_only':policy.get('date_only')or'refuse'}
  if not all(isinstance(v,str)for v in policy.values()):raise Problem('Invalid review policy.')
  if not isinstance(request.get('reviewer'),str):raise Problem('Reviewer must be a name or team identifier.')
  if not isinstance(request.get('preview_id'),str):raise Problem('Upload preview ID is required.')
  reviewer=request['reviewer'].strip()
  if not reviewer or len(reviewer)>80:raise Problem('Enter the reviewer’s name or team identifier (1–80 characters).')
  with self.connect()as db:
   p=self._get_preview(db,request.get('preview_id'));decisions=validate_mapping(p['kind'],p['headers'],request.get('mapping'),policy)
   corrections,resolutions=check_review_edits(p['headers'],p['rows'],request.get('corrections'),request.get('resolutions'))
   result=evaluate(p['kind'],p['headers'],p['rows'],decisions,policy,self.state(db),corrections,resolutions);state_hash=self.state_hash(db)
   identifier=str(uuid.uuid4());mapping_version='map-'+fingerprint({'mapping':decisions,'policy':policy})[:16]
   provenance={'scope':'single-user-local-prototype','content_sha256':p['content_sha256'],'source':p.get('source',{'source_format':'csv'}),'schema_version':SCHEMA_VERSION,'source_contract_sha256':CONTRACT['source_sha256'],'mapping_version':mapping_version,'mapping':decisions,'unit_rule_version':UNIT_VERSION,'calculation_version':CALC_VERSION,'model_version':self.mapper.metadata['version'],'model_sha256':self.mapper.hash,'reviewer':reviewer,'reviewed_at':utcnow(),'policy':policy,'review_edits_version':REVIEW_VERSION,'corrections':corrections,'conflict_decisions':resolutions,'asset_dataset_upload_ids':sorted({r['upload_id']for (kind,key),r in self.state(db).items()if kind=='assets'})}
   result.update({'validation_id':identifier,'preview_id':p['id'],'kind':p['kind'],'filename':p['filename'],'provenance':provenance,'expires_in_seconds':900})
   saved={'mapping':decisions,'policy':policy,'reviewer':reviewer,'corrections':corrections,'resolutions':resolutions}
   db.execute('INSERT INTO validations VALUES(?,?,?,?,?,?,NULL)',(identifier,p['id'],time.time(),json.dumps(saved),state_hash,json.dumps(result,allow_nan=False)))
  return result
 def commit(self,identifier,accept_warnings=False,confirm=False):
  if confirm is not True:raise Problem('Explicit import confirmation is required.')
  with self.connect()as db:
   db.execute('BEGIN IMMEDIATE');v=db.execute('SELECT * FROM validations WHERE id=?',(identifier,)).fetchone()
   if not v:raise Problem('Validation not found. Run validation first.',404)
   if v['committed']:return json.loads(db.execute('SELECT result FROM uploads WHERE id=?',(v['committed'],)).fetchone()['result'])|{'replayed':True}
   if v['created']<time.time()-900:raise Problem('Validation expired. Run validation again.',410)
   if v['state_hash']!=self.state_hash(db):raise Problem('Workspace changed after validation. Validate again before importing.',409)
   result=json.loads(v['result']);p=self._get_preview(db,v['preview_id']);saved=json.loads(v['request'])
   if not result['ledger']['accepted']:raise Problem('No new valid records to import. Resolve errors or review duplicate records.')
   if (result['ledger']['rejected']or any(i['severity']=='warning'for i in result['issues']))and accept_warnings is not True:raise Problem('Acknowledge the rejected rows and warnings before importing only the valid records.')
   # Re-evaluate on the locked current workspace; do not trust browser-supplied rows.
   check=evaluate(p['kind'],p['headers'],p['rows'],saved['mapping'],saved['policy'],self.state(db),saved.get('corrections'),saved.get('resolutions'))
   if check['ledger']!=result['ledger']or fingerprint(check['rows'])!=fingerprint(result['rows']):raise Problem('Validation is stale. Run validation again.',409)
   upload_id=str(uuid.uuid4());committed_at=utcnow();result.update({'upload_id':upload_id,'committed_at':committed_at,'replayed':False})
   result['provenance'].update({'dataset_version':upload_id,'dataset_fingerprint':fingerprint([i['data']for i in result['rows']if i['status']=='accepted']),'committed_at':committed_at})
   db.execute('INSERT INTO uploads VALUES(?,?,?,?,?,?,?,?)',(upload_id,committed_at,p['kind'],p['filename'],p['text'],json.dumps(result['provenance']),json.dumps(result['ledger']),json.dumps(result,allow_nan=False)))
   key=CONTRACT['datasets'][p['kind']]['key']
   for item in result['rows']:
    if item['status']=='accepted'and item.get('replaces'):
     moved=db.execute('INSERT INTO record_history(kind,natural_key,row_hash,data,upload_id,source_record,raw,transforms,replaced_by,replaced_at) SELECT kind,natural_key,row_hash,data,upload_id,source_record,raw,transforms,?,? FROM records WHERE kind=? AND natural_key=? AND row_hash=?',(upload_id,committed_at,p['kind'],item['key'],item['replaces'])).rowcount
     if moved!=1:raise Problem('The record chosen for replacement changed. Validate again.',409)
     db.execute('DELETE FROM records WHERE kind=? AND natural_key=?',(p['kind'],item['key']))
    if item['status']=='accepted':db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',(p['kind'],item['key'],item['row_hash'],json.dumps(item['data']),upload_id,item['record'],json.dumps(item['raw']),json.dumps(item['transforms'])))
   if self.fault_hook:self.fault_hook('after-records')
   result['link_check']=self.link_report(db)
   db.execute('UPDATE uploads SET result=? WHERE id=?',(json.dumps(result,allow_nan=False),upload_id))
   db.execute('INSERT INTO events(created,upload_id,event_type)VALUES(?,?,?)',(committed_at,upload_id,'ingestion_committed'))
   db.execute('UPDATE validations SET committed=? WHERE id=?',(upload_id,identifier))
  return result
 def link_report(self,db=None,limit=200):
  """Re-check every stored work order's equipment link against the current asset register."""
  if db is None:
   with self.connect()as db:return self.link_report(db,limit)
  assets={r['natural_key']for r in db.execute("SELECT natural_key FROM records WHERE kind='assets'")}
  linked=unassigned=0;unlinked=[]
  for r in db.execute("SELECT natural_key,data,upload_id FROM records WHERE kind='work-orders' ORDER BY natural_key"):
   eq=json.loads(r['data']).get('equipment_id')
   if not eq:unassigned+=1
   elif eq in assets:linked+=1
   else:unlinked.append({'work_order_id':r['natural_key'],'equipment_id':eq,'upload_id':r['upload_id']})
  total=linked+unassigned+len(unlinked)
  plans={r['natural_key'].split('|')[0]for r in db.execute("SELECT natural_key FROM records WHERE kind='job-plans'")};pm={'schedules':0,'equipment_missing':[],'job_plan_missing':[]}
  for r in db.execute("SELECT natural_key,data FROM records WHERE kind='pm-schedules' ORDER BY natural_key"):
   d=json.loads(r['data']);pm['schedules']+=1
   if assets and d.get('equipment_id')and d['equipment_id']not in assets:pm['equipment_missing'].append({'pm':r['natural_key'],'equipment_id':d['equipment_id']})
   if plans and d.get('job_plan_id')not in plans:pm['job_plan_missing'].append({'pm':r['natural_key'],'job_plan_id':d.get('job_plan_id')})
  pm.update({'equipment_checked':bool(assets),'job_plans_checked':bool(plans),'equipment_missing_count':len(pm['equipment_missing']),'job_plan_missing_count':len(pm['job_plan_missing']),'equipment_missing':pm['equipment_missing'][:limit],'job_plan_missing':pm['job_plan_missing'][:limit]})
  return {'pm_schedules':pm,'version':'asset-link-check-1.1','checked_at':utcnow(),'asset_register':bool(assets),'assets':len(assets),'work_orders':total,'linked':linked if assets else 0,'unverified':0 if assets else linked+len(unlinked),'unlinked_count':len(unlinked)if assets else 0,'unassigned':unassigned,'unlinked':unlinked[:limit]if assets else[],'definition':'Stored work orders whose equipment_id is not in the current local asset register. Checked after every import, whichever dataset arrives first.'}
 def history(self):
  with self.connect()as db:
   runs=[dict(r)for r in db.execute('SELECT id,created,kind,filename,ledger FROM uploads ORDER BY rowid DESC LIMIT 30')];counts={r['kind']:r['n']for r in db.execute('SELECT kind,count(*) AS n FROM records GROUP BY kind')};links=self.link_report(db,50)
  for r in runs:r['ledger']=json.loads(r['ledger'])
  return {'runs':runs,'counts':counts,'links':links}
 def result(self,identifier):
  with self.connect()as db:r=db.execute('SELECT result FROM uploads WHERE id=?',(identifier,)).fetchone()
  if not r:raise Problem('Import result not found.',404)
  return json.loads(r['result'])
 def validation(self,identifier):
  with self.connect()as db:r=db.execute('SELECT result FROM validations WHERE id=?',(identifier,)).fetchone()
  if not r:raise Problem('Validation not found.',404)
  return json.loads(r['result'])
