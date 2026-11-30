/* Optional browser test dependency: playwright. Runtime app has no npm dependencies. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('node:fs/promises');const path=require('node:path');const os=require('node:os');const {spawn}=require('node:child_process');const assert=require('node:assert/strict');const crypto=require('node:crypto');
const ROOT=path.resolve(__dirname,'..');const evidence=path.join(ROOT,'evidence');
const python=process.env.MVP_PYTHON||'python';const browserPath=process.env.MVP_BROWSER||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const checks=[],errors=[];let server,browser;
function check(name,value){assert.ok(value,name);checks.push({name,passed:true});}
async function run(){
 await fs.mkdir(path.join(evidence,'screenshots'),{recursive:true});
 const dataDir=await fs.mkdtemp(path.join(os.tmpdir(),'ganecon-browser-'));
 server=spawn(python,['-X','utf8',path.join(ROOT,'app.py'),'--port','0','--data-dir',dataDir],{cwd:ROOT,windowsHide:true,stdio:['ignore','pipe','pipe']});
 let log='';server.stderr.on('data',d=>log+=d.toString());
 const url=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(new Error('Server startup timeout '+log)),15000);server.stdout.on('data',d=>{const m=d.toString().match(/http:\/\/127\.0\.0\.1:\d+/);if(m){clearTimeout(timer);resolve(m[0]);}});server.on('exit',code=>{clearTimeout(timer);reject(new Error('Server exited '+code+' '+log));});});
 browser=await chromium.launch({executablePath:browserPath,headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:1000},deviceScaleFactor:1});const page=await context.newPage();
 page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 const shot=async name=>page.screenshot({path:path.join(evidence,'screenshots',name+'.png'),fullPage:true});
 await page.goto(url,{waitUntil:'networkidle'});check('Source page opens',await page.getByRole('heading',{name:'Start with the source.'}).isVisible());
 check('Empty workspace on fresh database',await page.locator('.workspace-count').innerText().then(s=>s.includes('0 assets')&&s.includes('0 work orders')));
 await shot('01-source-desktop');
 async function loadSample(file){await page.locator(`[data-sample="${file}"]`).click();await page.getByRole('heading',{name:'Make the mapping explicit.'}).waitFor();}
 async function confirmAll(){const count=await page.locator('[data-approve]').count();for(let i=0;i<count;i++)await page.locator(`[data-approve="${i}"]`).check();}
 async function validate(){await page.locator('#validate').click();await page.getByRole('heading',{name:'Check the full accounting.'}).waitFor();}
 async function commit(){await page.locator('#acknowledge').check();await page.locator('#commit').click();await page.getByRole('heading',{name:'Imported, with evidence.'}).waitFor();}
 await loadSample('assets.csv');check('No unreviewed mapping can be validated',await page.locator('#validate').isDisabled());
 check('ML maps Machine Tag to canonical equipment_id',await page.locator('[data-target="0"]').inputValue()==='equipment_id');
 await page.locator('#reviewer').fill('Team 19 · browser validation');
 // Check keyboard focus is preserved through a mapping approval rerender.
 await page.locator('[data-approve="0"]').focus();await page.keyboard.press('Space');check('Keyboard focus survives review update',await page.locator('[data-approve="0"]').evaluate(el=>el===document.activeElement));
 await confirmAll();await validate();check('Asset ledger accepts three records',await page.locator('.ledger-item.accepted strong').innerText()==='3');await commit();check('Asset import result is committed',await page.locator('.success-band').isVisible());
 await page.locator('#another').click();await loadSample('maintenance.csv');check('Time meaning resets for each new source',await page.locator('#time-origin').inputValue()==='');
 await page.locator('#time-origin').selectOption('reported');await page.locator('#currency').selectOption('AUD');await confirmAll();await shot('02-reviewed-mapping');await validate();
 check('Maintenance ledger accepts five records',await page.locator('.ledger-item.accepted strong').innerText()==='5');check('120min conversion is displayed as 2 hours',await page.locator('.conversion-cell').first().innerText().then(s=>s.includes('120min')&&s.includes('2 h')));
 check('Commit cannot occur without acknowledgement',await page.locator('#commit').isDisabled());await shot('03-validation');await commit();
 check('Result displays known MTTR of 4 hours',await page.locator('.metrics>div').first().innerText().then(s=>s.includes('Mean restore time (MTTR)')&&s.includes('4 h')&&s.includes('3 qualifying')));
 check('Lineage contains dataset, mapping, units and model identity',await page.locator('.provenance').innerText().then(s=>['Dataset version','Mapping version','Unit rules','Model SHA-256'].every(x=>s.includes(x))));
 await shot('04-result');
 const [download]=await Promise.all([page.waitForEvent('download'),page.getByRole('link',{name:'Download normalised CSV'}).click()]);await download.saveAs(path.join(evidence,'browser-normalised.csv'));check('Normalised CSV download has canonical downtime 2',await fs.readFile(path.join(evidence,'browser-normalised.csv'),'utf8').then(s=>s.includes('WO-100')&&s.includes(',2.0,')));
 await page.locator('#another').click();await loadSample('quality-challenge.csv');await page.locator('#time-origin').selectOption('reported');await page.locator('#currency').selectOption('AUD');await confirmAll();await validate();
 check('Quality scenario ledger is 3 valid, 4 rejected, 1 duplicate',await page.locator('.ledger').innerText().then(s=>/Valid\s+3/.test(s)&&/Rejected\s+4/.test(s)&&/Duplicates\s+1/.test(s)));
 check('Unknown unit and asset errors visible',await page.locator('#main-content').innerText().then(s=>s.includes('Unknown duration unit: ticks')&&s.includes('does not exist in the local asset register')));await shot('05-quality-findings');await commit();
 await page.locator('[data-view="history"]').click();await page.getByRole('heading',{name:'A record of every import.'}).waitFor();check('Three imports retained in history',await page.locator('tbody tr').count()===3);
 await page.locator('[data-open]').filter({hasText:'Open result'}).first().click();await page.getByRole('heading',{name:'Imported, with evidence.'}).waitFor();check('History can reopen committed result',await page.locator('.success-band').isVisible());
 // Data is rendered as text; a malicious header must not create an element or execute code.
 await page.locator('#another').click();await page.locator('input[name="kind"][value="assets"]').check();
 await page.locator('#source-file').setInputFiles({name:'untrusted-header.csv',mimeType:'text/csv',buffer:Buffer.from('Machine Tag,<img src=x onerror=window.__MVP_XSS=1>\nXSS-A,sample\n')});
 await page.locator('#preview').click();await page.getByRole('heading',{name:'Make the mapping explicit.'}).waitFor();
 check('Untrusted header is displayed without HTML execution',await page.locator('.mapping-table').innerText().then(s=>s.includes('<img src=x'))&&await page.evaluate(()=>window.__MVP_XSS===undefined)&&await page.locator('img').count()===1);
 await page.locator('[data-view="evidence"]').click();await page.getByRole('heading',{name:'Measured checks, visible limits.'}).waitFor();check('Model validation evidence is displayed',await page.locator('#main-content').innerText().then(s=>s.includes('precision among suggestions')&&s.includes('held-out cases')&&s.includes('tfidf-centroid-1.0')));await shot('06-validation-evidence');
 await page.locator('[data-view="import"]').click();await page.locator('#back-source').click();await page.setViewportSize({width:390,height:844});await page.goto(url,{waitUntil:'networkidle'});await shot('07-source-mobile');
 check('Mobile page has no horizontal body overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));check('Browser console and page have no errors',errors.length===0);
 await context.close();await browser.close();browser=null;server.kill();
 const report={executed_at:new Date().toISOString(),browser:'Chromium / installed Chrome; isolated temporary profile',viewport:[1440,1000],mobile_viewport:[390,844],checks,passed:checks.length,failed:0,console_errors:errors,scope:'Isolated synthetic browser workflow; not client staging or stakeholder UAT.',temporary_data_directory:dataDir};
 await fs.writeFile(path.join(evidence,'browser-tests.json'),JSON.stringify(report,null,2));await fs.writeFile(path.join(evidence,'browser-server.log'),log);console.log(JSON.stringify({passed:checks.length,failed:0,console_errors:errors,screenshots:7}));
}
run().catch(async e=>{console.error(e);await fs.mkdir(evidence,{recursive:true});await fs.writeFile(path.join(evidence,'browser-tests.json'),JSON.stringify({executed_at:new Date().toISOString(),passed:checks.length,failed:1,checks,error:e.stack,console_errors:errors},null,2));process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();});
