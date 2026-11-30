"""Run: python app.py --port 8765. Local single-user prototype; no external calls."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse,unquote
import argparse,json,logging,mimetypes,sys
from core import Store,Problem,CONTRACT,SCHEMA_VERSION,MAX_BYTES,csv_export

ROOT=Path(__file__).resolve().parent
STATIC={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/favicon.svg':'favicon.svg'}
SAMPLES={'assets.csv','maintenance.csv','quality-challenge.csv'}

def make_handler(store):
 class Handler(BaseHTTPRequestHandler):
  server_version='GaneconPrototype/1.0'
  def log_message(self,fmt,*args):logging.info('%s %s',self.command,self.path.split('?')[0])
  def send(self,status,body,content_type='application/json; charset=utf-8',download=None):
   if isinstance(body,(dict,list)):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode('utf-8')
   elif isinstance(body,str):body=body.encode('utf-8')
   self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
   if download:self.send_header('Content-Disposition',f'attachment; filename="{download}"')
   self.end_headers();self.wfile.write(body)
  def host_ok(self):
   return self.headers.get('Host','')in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
  def do_GET(self):
   try:
    if not self.host_ok():raise Problem('This prototype serves localhost only.',403)
    path=unquote(urlparse(self.path).path)
    if path in STATIC:
     p=ROOT/'static'/STATIC[path];return self.send(200,p.read_bytes(),mimetypes.guess_type(p.name)[0]or'application/octet-stream')
    if path.startswith('/samples/')and path[9:]in SAMPLES:return self.send(200,(ROOT/'samples'/path[9:]).read_bytes(),'text/csv; charset=utf-8',path[9:])
    if path=='/api/meta':
     evidence_path=ROOT/'evidence/validation_report.json';evidence=json.loads(evidence_path.read_text(encoding='utf-8'))if evidence_path.exists()else None
     return self.send(200,{'contract':CONTRACT,'schema_version':SCHEMA_VERSION,'model':store.mapper.metadata,'history':store.history(),'evidence':evidence,'scope':'Local single-user prototype. Use synthetic or de-identified data. No client-platform connection.'})
    if path=='/api/history':return self.send(200,store.history())
    if path=='/api/links':return self.send(200,store.link_report())
    if path.startswith('/api/results/'):
     suffix=path[len('/api/results/'):];is_csv=suffix.endswith('.csv');identifier=suffix[:-4]if is_csv else suffix;result=store.result(identifier)
     if is_csv:
      columns=[c['key']for c in CONTRACT['datasets'][result['kind']]['columns']];rows=[i['data']for i in result['rows']if i['status']=='accepted']
      return self.send(200,csv_export(rows,columns),'text/csv; charset=utf-8','normalised-records.csv')
     return self.send(200,result)
    if path.startswith('/api/issues/'):
     result=store.validation(path[len('/api/issues/'):]);return self.send(200,csv_export(result['issues'],['record','severity','field','message']),'text/csv; charset=utf-8','validation-issues.csv')
    raise Problem('Not found.',404)
   except Problem as e:self.send(e.status,{'error':e.message,'details':e.details})
   except Exception:logging.exception('Request failed');self.send(500,{'error':'Local server error. No successful import is assumed. Check the server log and retry validation.'})
  def drain(self):
   # Read an unread request body before an early refusal; on Windows, closing with unread data aborts the response.
   if getattr(self,'body_read',False):return
   try:length=int(self.headers.get('Content-Length','0'))
   except ValueError:return
   if 0<length<=MAX_BYTES*3:self.rfile.read(length)
   self.body_read=True
  def do_POST(self):
   self.body_read=False
   try:
    if not self.host_ok():raise Problem('This prototype serves localhost only.',403)
    origins={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
    if self.headers.get('Origin')not in origins|{None}:raise Problem('Cross-origin requests are refused.',403)
    if self.headers.get('X-Prototype-Request')!='1':raise Problem('Missing same-origin request header.',403)
    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise Problem('Send JSON requests.',415)
    try:length=int(self.headers.get('Content-Length','0'))
    except ValueError:raise Problem('Invalid request length.',400)
    if not 0<length<=MAX_BYTES*3:raise Problem('Request size exceeds the prototype limit.',413)
    raw=self.rfile.read(length);self.body_read=True
    try:body=json.loads(raw.decode('utf-8'),parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Non-finite JSON')))
    except (ValueError,UnicodeDecodeError):raise Problem('Invalid UTF-8 JSON.',400)
    if not isinstance(body,dict):raise Problem('A JSON object is required.',400)
    path=urlparse(self.path).path
    if path=='/api/preview':return self.send(200,store.preview(body.get('kind'),body.get('filename'),body.get('text'),body.get('xlsx_base64')))
    if path=='/api/validate':return self.send(200,store.validate(body))
    if path=='/api/commit':
     if not isinstance(body.get('validation_id'),str):raise Problem('Validation ID is required.',400)
     return self.send(200,store.commit(body['validation_id'],body.get('accept_warnings'),body.get('confirm')))
    raise Problem('Not found.',404)
   except Problem as e:self.drain();self.send(e.status,{'error':e.message,'details':e.details})
   except Exception:logging.exception('Request failed');self.send(500,{'error':'Local server error. The import transaction was rolled back. Run validation again.'})
 return Handler

def run():
 p=argparse.ArgumentParser(description='Ganecon standalone ingestion MVP');p.add_argument('--port',type=int,default=8765);p.add_argument('--data-dir',default=str(ROOT/'data'));args=p.parse_args()
 logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
 store=Store(args.data_dir);server=ThreadingHTTPServer(('127.0.0.1',args.port),make_handler(store))
 print(f'Ganecon MVP: http://127.0.0.1:{server.server_port}\nData: {store.path}\nLocal prototype; no client platform connection. Press Ctrl+C to stop.',flush=True)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()

if __name__=='__main__':run()
