'use strict';
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n};
const money=n=>n===null||n===undefined?'—':(n<0n?'−':'')+'₹'+(n<0n?-n:n).toString().padStart(3,'0').slice(0,-2).replace(/\B(?=(\d{3})+(?!\d))/g,',')+'.'+(n<0n?-n:n).toString().padStart(3,'0').slice(-2);
const total=rs=>rs.reduce((a,r)=>a+r.paise,0n), abs=x=>x<0n?-x:x;
const roles=['original','report'], fields=['id','date','amount','scope'];
const MAX_BYTES=5_000_000,PAGE=40;
const FINDING_NAMES={Missing:'Missing records',Extra:'Extra records',Duplicate:'Repeated IDs','Amount changed':'Changed amounts','Amount not checked':'Date differs'};
function findingLabel(f){return f.kind==='Amount not checked'?'Date differs — amount not compared':f.kind+(f.kind==='Duplicate'?' ('+f.role.toLowerCase()+')':'')}
let input={original:null,report:null}, metadata={original:null,report:null}, versions={original:0,report:0}, working=false, session=null, records=[], findings=[], reviewed=new Set(), selection=null, pageIndex=0,reviewIndex=0,evidenceIndex=0, queryEpoch=0;
let workerSource=$('worker-source').textContent;
let mappingPast=[],mappingFuture=[],mappingCurrent=null,reviewPast=[],reviewFuture=[];
const clearResultIds=['file-label','verdict','verdict-note','source-total','report-total','delta-total','finding-count','finding-detail','source-count','report-count','status-footer','source-mapped','report-mapped','record-detail','result-rows','review-list','review-progress','evidence-description','evidence-rows','query-choice','verified-sql','query-result','query-status','download-status'];
// A single comparison worker may wait in RAM for explicit precision approval.
// It is discarded on every input/mapping change, cancellation or expiry.
function disposeWorker(handle){if(!handle)return;handle.w.terminate();URL.revokeObjectURL(handle.u)}
let pendingPrecision=null,precisionWorker=null,precisionTimer=null,precisionPage=0,precisionScope=null;
const PRECISION_PAGE=5;
function reviewScope(){return JSON.stringify([versions,snapshotMapping(),currentLayouts(),$('confirm-map').checked])}
function takePrecisionWorker(){const handle=precisionWorker;precisionWorker=null;clearTimeout(precisionTimer);precisionTimer=null;return handle}
function job(data,ms=25000,onProgress=()=>{},retained=null){
 return new Promise((resolve,reject)=>{
  let handle=retained;
  if(!handle){
   const u=URL.createObjectURL(new Blob([workerSource],{type:'text/javascript'}));
   try{handle={u,w:new Worker(u)}}catch(e){URL.revokeObjectURL(u);reject(e);return}
  }
  const {w}=handle;let finished=false;
  const finish=(err,result)=>{
   if(finished)return;finished=true;clearTimeout(timer);
   if(!err&&data.type==='compare'&&result?.precisionReview)resolve({...result,retainedWorker:handle});
   else{disposeWorker(handle);err?reject(err):resolve(result)}
  };
  const timer=setTimeout(()=>finish(Error('Operation timed out. Try a smaller file or query.')),ms);
  w.onmessage=e=>{if(e.data.progress){onProgress(e.data.progress);return}e.data.ok?finish(null,e.data):finish(Error(e.data.error))};
  w.onerror=e=>finish(Error(e.message||'Local worker failed.'));
  try{w.postMessage(data)}catch(e){finish(e)}
 });
}
function error(text=''){disposeWorker(takePrecisionWorker());pendingPrecision=null;precisionScope=null;$('precision-review').hidden=true;$('precision-preview').replaceChildren();$('precision-pages').hidden=true;$('error').hidden=!text;$('error').textContent=text;}
function renderPrecision(){
 if(!pendingPrecision)return;
 const rows=pendingPrecision,start=precisionPage*PRECISION_PAGE,end=Math.min(start+PRECISION_PAGE,rows.length);
 $('precision-message').textContent=rows.length+' amount'+(rows.length===1?' needs':'s need')+' your approval. Nothing has been compared yet.';
 const box=$('precision-preview');box.replaceChildren();
 for(const x of rows.slice(start,end)){
  const card=el('div',undefined,'precision-card');card.append(el('strong',x.location,'precision-location'));
  const values=el('div',undefined,'precision-values');
  for(const [label,value] of [['Stored amount',x.raw],['Proposed amount',x.proposed]]){
   const v=el('div');v.append(el('span',label,'small muted'),el('b',value));values.append(v);
  }card.append(values);box.append(card);
 }
 $('precision-pages').hidden=rows.length<=PRECISION_PAGE;$('precision-page-info').textContent=(start+1)+'–'+end+' of '+rows.length;
 $('precision-prev').disabled=precisionPage===0;$('precision-next').disabled=end===rows.length;
}
function showPrecision(rows,handle){
 pendingPrecision=rows;precisionWorker=handle;precisionScope=reviewScope();precisionPage=0;renderPrecision();$('precision-review').hidden=false;
 precisionTimer=setTimeout(()=>error('Precision review expired. Select Compare files again.'),300000);
 $('precision-title').focus({preventScroll:true});$('precision-title').scrollIntoView({block:'start'});
}
$('precision-prev').onclick=()=>{if(precisionPage>0){precisionPage--;renderPrecision();$('precision-title').scrollIntoView({block:'start'})}};
$('precision-next').onclick=()=>{if(pendingPrecision&&(precisionPage+1)*PRECISION_PAGE<pendingPrecision.length){precisionPage++;renderPrecision();$('precision-title').scrollIntoView({block:'start'})}};
$('precision-cancel').onclick=()=>{error();$('run').focus()};
function page(name){$('home').hidden=name!=='home';$('workspace').hidden=name!=='workspace';document.querySelectorAll('.nav').forEach(n=>{const active=n.dataset.page===name;n.classList.toggle('active',active);if(active)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current')}); if(location.hash!=='#'+name)history.replaceState(null,'','#'+name);window.scrollTo(0,0)}
document.querySelector('.brand').addEventListener('click',event=>{event.preventDefault();page('home')});
document.querySelectorAll('[data-page]').forEach(b=>b.addEventListener('click',()=>page(b.dataset.page))); window.addEventListener('hashchange',()=>page(location.hash==='#workspace'?'workspace':'home'));
function table(container,headers,rows,classes='ledger'){container.replaceChildren();const wrap=el('div',undefined,classes),t=el('table'),h=el('thead'),tr=el('tr');headers.forEach(v=>tr.append(el('th',v)));h.append(tr);t.append(h);const body=el('tbody');for(const values of rows){const r=el('tr');values.forEach(v=>r.append(el('td',v??'—')));body.append(r)}t.append(body);wrap.append(t);container.append(wrap)}
let recipeEpoch=0,loadingRecipe=false;
function updateMap(){
 recipeEpoch++;loadingRecipe=false;
 mappingPast=[];mappingFuture=[];mappingCurrent=null;updateMappingHistory();
 $('mapping').hidden=!(metadata.original&&metadata.report);
 $('confirm-map').checked=false;$('recipe-status').textContent='';
 $('shared-basis').replaceChildren(new Option('Choose what both amounts include',''),...Object.entries(AMOUNT_BASES).map(([value,label])=>new Option(label,value)),new Option('Different totals / not sure','unknown'));
 updateRun();if($('mapping').hidden)return;
 for(const role of roles){const headers=metadata[role].header;
  for(const f of fields){const sel=$(role+'-'+f);sel.replaceChildren(new Option(f==='scope'?'No scope (single ID)':'Choose column.',''));headers.forEach(h=>sel.add(new Option(h,h)));const candidate=suggestedColumn(headers,f);if(candidate)sel.value=candidate}
 }
 mappingCurrent=snapshotMapping();$('column-editor').open=!mappingValid();updateMappingHistory();updateRun();
}
function getMap(role){return {...Object.fromEntries(fields.map(f=>[f,$(role+'-'+f).value])),basis:$('shared-basis').value}}
function renderMappingSummary(){
 const box=$('mapping-summary');box.replaceChildren();const head=el('div',undefined,'mapping-summary-row small muted');head.append(el('span','Field'),el('span','Original'),el('span',''),el('span','Report'));box.append(head);
 for(const [field,label] of [['id','Record ID'],['date','Date'],['amount','Amount'],['scope','Supplier / branch ID']]){
  const a=getMap('original')[field],b=getMap('report')[field],row=el('div',undefined,'mapping-summary-row');
  row.append(el('strong',label),el('span',a|| (field==='scope'?'Not used':'Choose column')),el('span','→','mapping-arrow'),el('span',b||(field==='scope'?'Not used':'Choose column')));
  box.append(row);
 }
}

function mappingValid(){const a=getMap('original'),b=getMap('report');return Boolean(a.scope)===Boolean(b.scope)&&[a,b].every(m=>{const vals=[m.id,m.date,m.amount,...(m.scope?[m.scope]:[])];return vals.every(Boolean)&&new Set(vals).size===vals.length})}
function updateRun(){
 const ready=!loadingRecipe&&!!(metadata.original&&metadata.report),valid=ready&&mappingValid();
 $('recipe-panel').hidden=!(metadata.original&&metadata.report);
 for(const [id,active] of [['step-files',!ready],['step-columns',ready]]){if(active)$(id).setAttribute('aria-current','step');else $(id).removeAttribute('aria-current')}
 const basis=$('shared-basis').value,comparable=Object.hasOwn(AMOUNT_BASES,basis);
 $('shared-basis').setAttribute('aria-invalid',String(ready&&!comparable));
 $('basis-status').classList.toggle('basis-required',ready&&!comparable);
 $('basis-status').textContent=comparable?'Both files use '+AMOUNT_BASES[basis]+'. Verify against both export settings.':basis==='unknown'?'Different or uncertain amounts cannot be compared. Check both exports first.':'Required: choose what the amounts in both files include.';
 if(ready)renderMappingSummary();
 $('confirm-map').disabled=working||loadingRecipe||!valid||!comparable;
 // Keep the action available once both files are ready; the click validates first.
 for(const role of roles)for(const f of fields)$(role+'-'+f).removeAttribute('aria-invalid');
 $('confirm-map').removeAttribute('aria-invalid');
 $('run').disabled=working||!!session||!ready;
 $('recipe-save').disabled=working||!valid||!comparable||!$('confirm-map').checked;
 $('recipe-load').disabled=working||!ready;
}
function flagRequired(field,message){
 const control=$(field);if($('column-editor').contains(control))$('column-editor').open=true;control.setAttribute('aria-invalid','true');error(message);
 control.scrollIntoView({block:'center',inline:'nearest'});control.focus();return false;
}
function validateComparison(){
 for(const role of roles){const m=getMap(role),seen=new Set();for(const f of ['id','date','amount',...(m.scope?['scope']:[])]){
  if(!m[f]||seen.has(m[f]))return flagRequired(role+'-'+f,'Choose distinct ID, date and amount columns in both files.');seen.add(m[f]);
 }}
 if(Boolean(getMap('original').scope)!==Boolean(getMap('report').scope))return flagRequired(getMap('original').scope?'report-scope':'original-scope','Choose a scope column in both files, or neither.');
 try{requireComparableBasis($('shared-basis').value,$('shared-basis').value)}catch{return flagRequired('shared-basis',$('basis-status').textContent)}
 if(!$('confirm-map').checked)return flagRequired('confirm-map','Confirm the selected columns and amount meaning before comparing.');
 return mappingValid();
}
function currentLayouts(){return Object.fromEntries(roles.map(role=>[role,metadata[role].layout??{format:'csv'}]))}
function currentHeaders(){return Object.fromEntries(roles.map(role=>[role,metadata[role].header]))}
$('recipe-save').onclick=()=>{
 if($('recipe-save').disabled)return;
 try{
  const text=JSON.stringify(createRecipe(currentHeaders(),snapshotMapping(),currentLayouts()),null,2);
  const blob=new Blob([text],{type:'application/json'});
  if(blob.size>RECIPE_LIMIT)throw Error('Recipe metadata exceeds 64 KB; cannot save this setup.');
  const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='export-replay-recipe.json';a.hidden=true;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
  $('recipe-status').textContent='Recipe downloaded. Keep it on your device.';
 }catch(e){error(e.message)}
};
$('recipe-load').onclick=()=>{if(!$('recipe-load').disabled)$('recipe-file').click()};
$('recipe-file').onchange=async event=>{
 const file=event.target.files[0];event.target.value='';
 if(!file||$('recipe-load').disabled)return;
 const epoch=++recipeEpoch;
 loadingRecipe=true;error();invalidateResult();$('confirm-map').checked=false;
 $('recipe-status').textContent='';updateRun();
 try{
  if(file.size>RECIPE_LIMIT)throw Error('Recipe must be at most 64 KB.');
  const bytes=await file.arrayBuffer();
  if(epoch!==recipeEpoch)return;
  let recipe;
  try{recipe=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes))}
  catch{throw Error('Choose a valid UTF-8 JSON recipe.')}
  const mappings=validateRecipe(recipe,currentHeaders(),currentLayouts());
  mappingPast.push(mappingCurrent);mappingFuture=[];restoreMapping(mappings);
  $('recipe-status').textContent='Recipe loaded. Check the columns and amount meaning, then confirm this file pair.';
 }catch(e){
  if(epoch!==recipeEpoch)return;
  if(e instanceof HeaderChange){
   // Never carry suggestions or old history across a rejected schema.
   for(const role of roles)for(const field of fields)$(role+'-'+field).value='';$('shared-basis').value='';$('column-editor').open=true;
   mappingPast=[];mappingFuture=[];mappingCurrent=snapshotMapping();updateMappingHistory();
  }
  error('Recipe not loaded: '+e.message);
 }finally{if(epoch===recipeEpoch){loadingRecipe=false;updateRun()}}
};
function snapshotMapping(){return Object.fromEntries(roles.map(role=>[role,getMap(role)]))}
function updateMappingHistory(){$('map-undo').disabled=working||!mappingPast.length;$('map-redo').disabled=working||!mappingFuture.length}
function clearResultSession(){queryEpoch++;session=null;records=[];findings=[];reviewed.clear();reviewPast=[];reviewFuture=[];selection=null;for(const id of clearResultIds)$(id).replaceChildren();$('query').value='';$('search').value='';$('review-search').value='';$('file-preview').open=false;$('return-results').hidden=true;$('results').hidden=true;updateReviewHistory();}
function invalidateResult(){if(!session)return;clearResultSession();$('busy').textContent='Inputs changed. Confirm columns and run a new comparison.'}
function restoreMapping(snapshot){recipeEpoch++;loadingRecipe=false;error();$('recipe-status').textContent='';for(const role of roles)for(const f of fields)$(role+'-'+f).value=snapshot[role][f];$('shared-basis').value=snapshot.original.basis===snapshot.report.basis?snapshot.original.basis:'unknown';if(!mappingValid())$('column-editor').open=true;mappingCurrent=snapshot;$('confirm-map').checked=false;invalidateResult();updateMappingHistory();updateRun();}
function mappingChanged(){if(!mappingCurrent)return;recipeEpoch++;loadingRecipe=false;error();$('recipe-status').textContent='';const n=snapshotMapping();if(JSON.stringify(n)===JSON.stringify(mappingCurrent))return;mappingPast.push(mappingCurrent);mappingFuture=[];mappingCurrent=n;$('confirm-map').checked=false;invalidateResult();updateMappingHistory();updateRun();}
for(const role of roles)for(const f of fields)$(role+'-'+f).addEventListener('change',mappingChanged);$('shared-basis').addEventListener('change',mappingChanged);$('confirm-map').addEventListener('change',()=>{error();if(!$('confirm-map').checked)invalidateResult();updateRun()});
$('map-undo').onclick=()=>{if(!mappingPast.length||working)return;mappingFuture.push(mappingCurrent);restoreMapping(mappingPast.pop())};
$('map-redo').onclick=()=>{if(!mappingFuture.length||working)return;mappingPast.push(mappingCurrent);restoreMapping(mappingFuture.pop())};
$('edit-files').onclick=()=>{if(!session)return;queryEpoch++;$('results').hidden=true;$('setup').hidden=false;$('return-results').hidden=false;$('busy').textContent='Files and mappings kept. Changing either clears the old results and review decisions.';updateRun();window.scrollTo(0,0)};
$('return-results').onclick=()=>{if(!session)return;$('setup').hidden=true;$('results').hidden=false;$('return-results').hidden=true;$('busy').textContent='';window.scrollTo(0,0)};

function showFilePreview(role){const d=$(role+'-preview-details');d.hidden=false;d.open=!matchMedia('(max-width:820px)').matches;}
function showXlsxPreview(role,file,layout,result){
 metadata[role]={...result,layout};
 $(role+'-sheet').value=layout.sheet;$(role+'-header-row').value=String(layout.headerRow);
 $(role+'-meta').textContent=file.name+' · '+layout.sheet+' · '+result.count.toLocaleString()+' rows · Header row '+layout.headerRow+(layout.headerRow>1?' ('+(layout.headerRow-1)+' earlier rows excluded)':'');
 table($(role+'-preview'),['Row',...result.header],result.rows.map(r=>[r.line,...r.fields]));showFilePreview(role);
 $(role+'-workbook').open=false;updateMap();
}
function showDiscovery(role,file,result){
 const sheet=$(role+'-sheet');sheet.replaceChildren(new Option('Choose a worksheet',''));
 for(const item of result.sheets){const option=new Option(item.name+(item.hidden?' (hidden)':''),item.name);option.disabled=item.hidden;sheet.add(option)}
 sheet.value=result.sheet||'';$(role+'-header-row').value='1';$(role+'-workbook').hidden=false;
 if(result.preview){showXlsxPreview(role,file,result.layout,result.preview);return;}
 $(role+'-workbook').open=true;$(role+'-meta').textContent=file.name+' · '+result.reason;
}
async function setFile(role,file,sample=false){
  $('busy').textContent='';invalidateResult();const v=++versions[role];input[role]=file;metadata[role]=null;$(role+'-preview').replaceChildren();$(role+'-preview-details').hidden=true;$(role+'-workbook').hidden=true;$(role+'-sheet').replaceChildren();error();updateMap();
  if(!file){$(role+'-meta').textContent='No file selected.';return}
  $(role+'-meta').textContent=file.name+' · reading locally…';
  if(file.size>MAX_BYTES){$(role+'-meta').textContent='File exceeds 5 MB. This draft does not accept larger files.';input[role]=null;error('Choose a file up to 5,000,000 bytes.');return;}
  try {
   if(/\.xlsx$/i.test(file.name)){
    const {result}=await job({type:'xlsx-discover',file,role},25000,stage=>{if(v===versions[role])$(role+'-meta').textContent=file.name+' · '+stage});
    if(v!==versions[role])return;
    showDiscovery(role,file,result);
    return;
   }
   if(!/\.csv$/i.test(file.name))throw Error('Choose a .csv or .xlsx file.');
   const {result}=await job({type:'inspect',file,role},25000,stage=>{if(v===versions[role])$(role+'-meta').textContent=file.name+' · '+stage});
   if(v!==versions[role])return;
   metadata[role]={...result,layout:{format:'csv'}};$(role+'-meta').textContent=(sample?'Sample loaded: ':'')+file.name+' · '+result.count.toLocaleString()+' rows · '+file.size.toLocaleString()+' bytes';
   table($(role+'-preview'),['Line',...result.header],result.rows.map(r=>[r.line,...r.fields]));showFilePreview(role);updateMap();
  }catch(e){if(v!==versions[role])return;$(role+'-meta').textContent=file.name+' · '+e.message;error(e.message);updateRun()}
}
for(const role of roles){
 $(role+'-file').addEventListener('change',e=>setFile(role,e.target.files[0]||null));
 function invalidateWorksheet(){
  ++versions[role];metadata[role]=null;$(role+'-preview').replaceChildren();$(role+'-preview-details').hidden=true;invalidateResult();error();updateMap();
  if(input[role])$(role+'-meta').textContent=input[role].name+' · preview the selected worksheet';
 }
 $(role+'-header-row').addEventListener('input',invalidateWorksheet);
 $(role+'-sheet').addEventListener('change',async()=>{
  invalidateWorksheet();const v=versions[role],file=input[role],sheet=$(role+'-sheet').value;
  if(!file||!sheet)return;
  $(role+'-meta').textContent=file.name+' · finding header…';
  try{const {result}=await job({type:'xlsx-discover',file,role,sheet});if(v===versions[role])showDiscovery(role,file,result)}
  catch(e){if(v===versions[role]){$(role+'-meta').textContent=file.name+' · '+e.message;error(e.message);updateRun()}}
 });
 $(role+'-sheet-preview').onclick=async()=>{
  if(working||!input[role])return;
  invalidateWorksheet();const v=versions[role],file=input[role],sheet=$(role+'-sheet').value,headerRow=Number($(role+'-header-row').value);
  if(!sheet||!Number.isInteger(headerRow)||headerRow<1){error('Choose a worksheet and valid header row.');return}
  const layout={format:'xlsx',sheet,headerRow};
  $(role+'-meta').textContent=file.name+' · inspecting worksheet…';
  try{
   const {result}=await job({type:'inspect',file,role,layout});
   if(v!==versions[role])return;
   showXlsxPreview(role,file,layout,result);
  }catch(e){if(v===versions[role]){$(role+'-meta').textContent=file.name+' · '+e.message;error(e.message);updateRun()}}
 };
}
const sampleSource='order_id,order_date,order_total_inr\n4101,2026-12-08,1250.00\n4102,2026-12-08,799.00\n4103,2026-12-08,799.00\n4104,2026-12-08,459.50\n',
sampleReport='reference,date,amount\n4101,2026-12-08,1250.00\n4102,2026-12-08,799.00\n4102,2026-12-08,799.00\n4104,2026-12-08,459.50\n';
const invoiceSource="supplier_id,invoice_id,invoice_date,invoice_amount\nSUP-A,1042,2026-12-08,1000.00\nSUP-B,1042,2026-12-08,500.00\nSUP-C,0007,2026-12-08,250.00\nSUP-D,1043,2026-12-08,250.00\nSUP-E,INV5,2026-12-08,99.99\n",
invoiceReport="vendor_id,reference,date,amount\nSUP-B,1042,2026-12-08,500.01\nSUP-A,1042,2026-12-08,1000.00\nSUP-D,1043,2026-12-08,250.00\nSUP-D,1043,2026-12-08,250.00\nSUP-E,INV5,2026-12-08,99.99\nSUP-F,NEW,2026-12-08,0.00\n";
function reset(){recipeEpoch++;loadingRecipe=false;mappingPast=[];mappingFuture=[];mappingCurrent=null;reviewPast=[];reviewFuture=[];$('return-results').hidden=true;updateMappingHistory();updateReviewHistory();queryEpoch++;for(const id of clearResultIds)$(id).replaceChildren();$('query').value='';$('search').value='';$('review-search').value='';$('file-preview').open=false;session=null;records=[];findings=[];reviewed.clear();selection=null;pageIndex=reviewIndex=evidenceIndex=0;error();$('results').hidden=true;$('setup').hidden=false;for(const role of roles){++versions[role];input[role]=metadata[role]=null;$(role+'-file').value='';$(role+'-workbook').hidden=true;$(role+'-sheet').replaceChildren();$(role+'-meta').textContent='No file selected.';$(role+'-preview').replaceChildren();$(role+'-preview-details').hidden=true;for(const field of fields)$(role+'-'+field).replaceChildren()} $('mapping').hidden=true;$('shared-basis').value='';$('recipe-status').textContent='';$('confirm-map').checked=false;$('busy').textContent='';$('query-result').replaceChildren();$('query-status').textContent='';updateRun();window.scrollTo(0,0)}
async function useSample(invoice=false){
 if(working)return;
 page('workspace');reset();
 const loading=Promise.all([
  setFile('original',new File([invoice?invoiceSource:sampleSource],invoice?'ca-pilot-original.csv':'sales_v1.csv',{type:'text/csv'}),true),
  setFile('report',new File([invoice?invoiceReport:sampleReport],invoice?'ca-pilot-report.csv':'sales_v2.csv',{type:'text/csv'}),true)
 ]);
 const selectedVersions={...versions};
 await loading;
 // These two known fixtures need supplier scope; never infer it for client files.
 // If the user changed an input while parsing, do not overwrite their mapping.
 if(roles.every(role=>versions[role]===selectedVersions[role]&&metadata[role])){
  $('shared-basis').value='untaxed';
  if(invoice){$('original-scope').value='supplier_id';$('report-scope').value='vendor_id';}
  mappingCurrent=snapshotMapping();updateMappingHistory();updateRun();
  if(invoice)$('busy').textContent='Invoice sample: supplier scope keeps identical invoice numbers from different suppliers separate. Confirm the mapping to compare.';
 }
}
$('home-example').onclick=()=>useSample();$('use-example').onclick=()=>useSample();
$('home-invoice-example').onclick=()=>useSample(true);$('use-invoice-example').onclick=()=>useSample(true);$('restart').onclick=reset;
$('run').addEventListener('click',()=>runComparison());
$('precision-approve').onclick=()=>{if(pendingPrecision)runComparison(pendingPrecision)};
async function runComparison(approvedPrecision){if($('run').disabled)return;const handle=approvedPrecision&&approvedPrecision===pendingPrecision&&precisionScope===reviewScope()?takePrecisionWorker():null;error();if(!validateComparison()){disposeWorker(handle);return}if(approvedPrecision&&!handle){error('Precision review expired. Select Compare files again.');return}working=true;updateRun();updateMappingHistory();$('busy').textContent='Checking locally…';for(const role of roles)for(const field of ['file','sheet','header-row','sheet-preview'])$(role+'-'+field).disabled=true;$('use-example').disabled=true;$('use-invoice-example').disabled=true;for(const role of roles)for(const f of fields)$(role+'-'+f).disabled=true;$('shared-basis').disabled=true;$('confirm-map').disabled=true;
try{
 const request=handle?{type:'approve-precision',approvedPrecision}:{type:'compare',source:input.original,report:input.report,sourceMap:getMap('original'),reportMap:getMap('report'),layouts:currentLayouts()};
 const r=await job(request,40000,stage=>{$('busy').textContent=stage},handle);if(r.precisionReview){showPrecision(r.precisionReview,r.retainedWorker);return}initResults(r);$('setup').hidden=true;$('results').hidden=false;window.scrollTo(0,0);
}catch(e){error(e.message)}finally{working=false;updateMappingHistory();$('busy').textContent='';for(const role of roles)for(const field of ['file','sheet','header-row','sheet-preview'])$(role+'-'+field).disabled=false;$('use-example').disabled=false;$('use-invoice-example').disabled=false;for(const role of roles)for(const f of fields)$(role+'-'+f).disabled=false;$('shared-basis').disabled=false;$('confirm-map').disabled=false;updateRun()}}
function group(data){let m=new Map();for(const row of data){if(!m.has(row.id))m.set(row.id,[]);m.get(row.id).push(row)}return m}
function displayIdentity(id){if(!session?.scoped)return id;const [scope,record]=JSON.parse(id);return 'Scope '+JSON.stringify(scope)+' / ID '+JSON.stringify(record)}
function initResults(r){
 session=r;$('download-menu').open=false;reviewed.clear();reviewPast=[];reviewFuture=[];updateReviewHistory();findings=r.result.findings.map((f,i)=>({...f,key:'f'+i}));
 const sm=group(r.source),rm=group(r.report),fm=new Map();for(const f of findings){if(!fm.has(f.id))fm.set(f.id,[]);fm.get(f.id).push(f)}
 records=[...new Set([...sm.keys(),...rm.keys()])].map(id=>{let source=sm.get(id)||[],report=rm.get(id)||[];return{id,source,report,findings:fm.get(id)||[],impact:total(report)-total(source)}});
 const {verdict,totals,counts}=r.result;const affected=records.filter(x=>x.findings.length).length;
 $('verdict-strip').className='verdict-strip'+(verdict==='PASS'?'':' fail');
 $('verdict').textContent=verdict==='PASS'?'No discrepancies detected':verdict==='INCOMPLETE'?'Comparison incomplete':affected+' record'+(affected===1?' differs':'s differ');
 $('verdict-note').textContent=verdict==='PASS'?'All supported exact-ID and amount checks passed.':verdict==='INCOMPLETE'?'One or more checks could not be completed; do not treat as clean.':'Review the findings before approving the report. Matching totals may conceal differences.';
 $('precision-result').hidden=!r.precision?.length;
 $('precision-result-note').textContent=(r.precision?.length||0)+' Excel amounts were converted to two decimal places with your approval. Results use those amounts, not the original extra digits.';
 if(r.precision?.length)$('verdict-note').textContent+=' Includes explicitly approved amount adjustments.';
 $('review-toggle').hidden=!findings.length;
 $('file-label').textContent=roles.map(role=>(role==='original'?'Original: ':'Report: ')+input[role].name+(r.layouts?.[role]?.format==='xlsx'?' / '+r.layouts[role].sheet:'')).join('  |  ')+'  |  '+AMOUNT_BASES[getMap('original').basis];
 $('source-total').textContent=money(totals.source.total);$('report-total').textContent=money(totals.report.total);$('delta-total').textContent=money(totals.source.total===null||totals.report.total===null?null:totals.report.total-totals.source.total);
 $('source-count').textContent=totals.source.count.toLocaleString()+' rows';$('report-count').textContent=totals.report.count.toLocaleString()+' rows';$('finding-count').textContent=findings.length.toLocaleString();$('finding-detail').textContent=Object.entries(counts).filter(([,v])=>v).map(([k,v])=>v+' '+FINDING_NAMES[k].toLowerCase()).join(' · ')||'All supported checks passed';
 $('status-footer').textContent=verdict+' · '+r.result.compared+' unique ID/date amount comparisons';$('file-preview').open=false;
 table($('source-mapped'),['Line','ID','Date','Amount'],r.source.slice(0,5).map(x=>[x.line,displayIdentity(x.id),x.date,money(x.paise)]));table($('report-mapped'),['Line','ID','Date','Amount'],r.report.slice(0,5).map(x=>[x.line,displayIdentity(x.id),x.date,money(x.paise)]));
 $('search').value='';$('filter').value=findings.length?'findings':'all';renderCategories(counts);$('sort').value='id';$('review-search').value='';$('review-filter').value='open';pageIndex=reviewIndex=evidenceIndex=0;selection=null;
 $('query-choice').replaceChildren();r.result.queries.forEach((q,i)=>$('query-choice').add(new Option(q.label,i)));chooseQuery();$('query-result').replaceChildren();$('query-status').textContent='';tab('comparison');renderComparison();renderEvidence();renderReview();
}
function rowText(rs){return rs.length?money(total(rs))+(rs.length>1?' ('+rs.length+' rows)':''):'—'}
function renderCategories(counts){
 const box=$('finding-categories');box.replaceChildren();box.hidden=!findings.length;
 for(const [kind,count] of Object.entries(counts)){
  if(!count)continue;
  const button=el('button',FINDING_NAMES[kind]+' · '+count,'secondary');button.dataset.filter='kind:'+kind;
  button.addEventListener('click',()=>{tab('comparison');$('search').value='';$('filter').value=button.dataset.filter;pageIndex=0;renderComparison();$('filter').scrollIntoView({block:'nearest'})});
  box.append(button);
 }
}
function syncCategories(){for(const button of $('finding-categories').children)button.setAttribute('aria-pressed',String(button.dataset.filter===$('filter').value))}
function pager(items,index,ids){
 const size=matchMedia('(max-width:820px)').matches?10:PAGE;
 const last=Math.max(0,Math.ceil(items.length/size)-1);index=Math.min(last,Math.max(0,index));$(ids[0]).textContent=items.length?(index*size+1)+'–'+Math.min((index+1)*size,items.length)+' of '+items.length:'0 results';$(ids[1]).disabled=index===0;$(ids[2]).disabled=index===last;return [items.slice(index*size,(index+1)*size),index]
}
function compareList(){
 let q=$('search').value.toLowerCase(),f=$('filter').value,sort=$('sort').value;
 return records.filter(x=>(!q||displayIdentity(x.id).toLowerCase().includes(q))&&(f==='all'||(f==='matched'?!x.findings.length:f.startsWith('kind:')?x.findings.some(item=>item.kind===f.slice(5)):!!x.findings.length))).sort((a,b)=>{
  let c=a.id.localeCompare(b.id,undefined,{numeric:false});if(sort==='id-desc')return -c;if(sort==='impact'){const A=abs(a.impact),B=abs(b.impact);return A===B?c:A>B?-1:1}return c;
 });
}
function renderComparison(){if(!session)return;syncCategories();let list;[list,pageIndex]=pager(compareList(),pageIndex,['page-info','prev','next']);let body=$('result-rows');body.replaceChildren();for(const r of list){const row=el('tr');row.tabIndex=0;row.dataset.id=r.id;row.classList.toggle('issue',r.findings.length>0);for(const [i,value] of [displayIdentity(r.id),rowText(r.source),rowText(r.report),r.findings.map(findingLabel).join('; ')||'No differences',money(r.impact)].entries()){let c=el('td',value,i===0?'idcell':undefined);if(i===0)c.dataset.id=r.id;row.append(c)}row.addEventListener('click',()=>chooseRecord(r,true));row.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();chooseRecord(r,true)}});body.append(row)}
 if(!list.length){let t=el('tr'),c=el('td','No matching records.','rows-empty');c.colSpan=5;t.append(c);body.append(t);selection=null;$('record-detail').replaceChildren(el('p','No record selected.','muted'));return}
 chooseRecord(list.find(r=>r.id===selection)||list[0]);
}
function chooseRecord(r,interactive=false){selection=r.id;for(const row of $('result-rows').children)row.classList.toggle('selected',row.dataset.id===r.id);let d=$('record-detail');d.replaceChildren(el('div','Record details','kicker'),el('h3',displayIdentity(r.id)),el('p',r.findings.map(findingLabel).join(' · ')||'No differences','record-summary'));
 for(const [label,rows] of [['Original',r.source],['Report',r.report]]){d.append(el('strong',label+' · '+rows.length+' row'+(rows.length===1?'':'s')));if(!rows.length){d.append(el('p','No matching row.','small muted'));continue}const pane=el('div');table(pane,['Line','Date','Amount'],rows.slice(0,20).map(x=>[x.line,x.date,money(x.paise)]),'detail-table');if(rows.length>20)pane.append(el('p','First 20 lines; full evidence in download.','small muted'));d.append(pane)}
 d.append(el('p','Difference (report − original): '+money(r.impact),'detail-footer'));
 if(matchMedia('(max-width:820px)').matches){
  const back=el('button','Back to selected record','secondary');back.onclick=()=>{const row=Array.from($('result-rows').children).find(x=>x.dataset.id===r.id);row?.focus();row?.scrollIntoView({block:'center'})};d.append(back);
  if(interactive){d.focus({preventScroll:true});d.scrollIntoView({block:'start'})}
 }
}
$('search').oninput=()=>{pageIndex=0;renderComparison()};$('filter').onchange=$('sort').onchange=()=>{pageIndex=0;renderComparison()};$('prev').onclick=()=>{pageIndex--;renderComparison()};$('next').onclick=()=>{pageIndex++;renderComparison()};
function lineList(rows,max=10){return rows.length?rows.slice(0,max).map(r=>r.line).join(', ')+(rows.length>max?' … ('+rows.length+' total)':''):'Absent'}
function updateReviewToggle(open){$('compare-view').hidden=open;$('review-view').hidden=!open;$('review-toggle').textContent=open?'Back to comparison':'Review findings'}
function tab(name){for(const n of ['comparison','evidence','sql'])$(n).hidden=n!==name;document.querySelectorAll('[data-tab]').forEach(b=>{b.classList.toggle('selected',b.dataset.tab===name);b.setAttribute('aria-selected',String(b.dataset.tab===name))});updateReviewToggle(false);if(name==='evidence')renderEvidence()}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.tab));$('review-toggle').onclick=()=>{const open=$('review-view').hidden;tab('comparison');updateReviewToggle(open);if(open)renderReview()};
function updateReviewHistory(){$('review-undo').disabled=!reviewPast.length;$('review-redo').disabled=!reviewFuture.length}
function applyReviewAction(action,after){const value=after?action.after:action.before;if(value)reviewed.add(action.key);else reviewed.delete(action.key);renderReview();renderEvidence();updateReviewHistory()}
function changeReview(key){const before=reviewed.has(key);const action={key,before,after:!before};reviewPast.push(action);reviewFuture=[];applyReviewAction(action,true)}
$('review-undo').onclick=()=>{if(!reviewPast.length)return;const action=reviewPast.pop();reviewFuture.push(action);applyReviewAction(action,false)};
$('review-redo').onclick=()=>{if(!reviewFuture.length)return;const action=reviewFuture.pop();reviewPast.push(action);applyReviewAction(action,true)};
function renderReview(){if(!session)return;const q=$('review-search').value.toLowerCase(), f=$('review-filter').value;let list=findings.filter(x=>(!q||displayIdentity(x.id).toLowerCase().includes(q))&&(f==='all'||(f==='reviewed'?reviewed.has(x.key):!reviewed.has(x.key))));
 $('review-progress').textContent=reviewed.size+' of '+findings.length+' reviewed · '+(findings.length-reviewed.size)+' open';
 [list,reviewIndex]=pager(list,reviewIndex,['review-page-info','review-prev','review-next']);let box=$('review-list');box.replaceChildren();
 if(!list.length)box.append(el('p','No findings in this view.','rows-empty'));
 for(const fnd of list){let row=el('div',undefined,'review-item');const done=reviewed.has(fnd.key);row.dataset.reviewed=String(done);let t=el('div'),head=el('div',undefined,'review-line');head.append(el('h3',displayIdentity(fnd.id)+' · '+findingLabel(fnd)),el('span',done?'Reviewed':'Not reviewed','badge neutral review-state'));t.append(head,el('p','Original lines: '+lineList(fnd.source)+' | Report lines: '+lineList(fnd.report),'review-source'));const button=el('button',done?'Reopen':'Mark reviewed','review-action');button.setAttribute('aria-pressed',String(done));button.onclick=()=>changeReview(fnd.key);row.append(t,button);box.append(row)}
}
$('review-search').oninput=$('review-filter').onchange=()=>{reviewIndex=0;renderReview()};$('review-prev').onclick=()=>{reviewIndex--;renderReview()};$('review-next').onclick=()=>{reviewIndex++;renderReview()};
function renderEvidence(){if(!session)return;let list;[list,evidenceIndex]=pager(findings,evidenceIndex,['evidence-page-info','evidence-prev','evidence-next']);$('evidence-description').textContent=findings.length+' findings · '+reviewed.size+' reviewed. Download includes every finding; record amounts and differences appear once per ID.';let body=$('evidence-rows');body.replaceChildren();for(const f of list){let tr=el('tr');for(const v of [displayIdentity(f.id),findingLabel(f),lineList(f.source),lineList(f.report),reviewed.has(f.key)?'Reviewed':'Not reviewed'])tr.append(el('td',v));body.append(tr)}}
$('evidence-prev').onclick=()=>{evidenceIndex--;renderEvidence()};$('evidence-next').onclick=()=>{evidenceIndex++;renderEvidence()};
function precisionRows(rows){return [['cell','stored_amount','approved_amount'],...rows.map(x=>[x.location,x.raw,x.proposed])]}
function savePrecision(rows,filename){
 if(!rows?.length)return;
 const u=URL.createObjectURL(new Blob(['\uFEFF'+precisionRows(rows).map(row=>row.map(x=>csvCell(x)).join(',')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=u;a.download=filename;a.hidden=true;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),10000);
}
$('precision-download').onclick=()=>savePrecision(pendingPrecision,'export-replay-proposed-amounts.csv');
$('precision-result-download').onclick=()=>savePrecision(session?.precision,'export-replay-approved-amounts.csv');
function csvCell(value,validatedNumber=false){let s=String(value??'');if(!validatedNumber&&/^[\s]*[=+@\-\t\r\n＝＋－＠]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
function evidenceRows(){const rows=[['record_id','finding','role','original_file','report_file','original_lines','report_lines','original_amount_paise','report_amount_paise','difference_paise','review_status']];
 const rec=new Map(records.map(x=>[x.id,x])),counted=new Set(),scoped=session.scoped===true;
 const workbook=Object.values(session.layouts??{}).some(x=>x.format==='xlsx');
 if(workbook)rows[0].push('original_sheet','report_sheet');
 if(scoped)rows[0].push('scope_id','invoice_id');
 for(const f of findings){const r=rec.get(f.id),first=!counted.has(f.id);counted.add(f.id);rows.push([f.id,f.kind,f.role,input.original.name,input.report.name,f.source.map(x=>x.line).join(';'),f.report.map(x=>x.line).join(';'),first&&r.source.length?total(r.source).toString():'',first&&r.report.length?total(r.report).toString():'',first?r.impact.toString():'',reviewed.has(f.key)?'Reviewed':'Not reviewed',...(workbook?[session.layouts.original.sheet??'',session.layouts.report.sheet??'']:[]),...(scoped?JSON.parse(f.id):[])]);}
 return rows;
}
function download(){if(!session)return;const rows=evidenceRows();
 const u=URL.createObjectURL(new Blob(['\uFEFF'+rows.map((row,i)=>row.map((value,j)=>csvCell(value,i>0&&j>=7&&j<=9)).join(',')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=u;a.download='export-replay-findings.csv';a.hidden=true;document.body.append(a);a.click();a.remove();$('download-status').textContent='Report prepared ('+findings.length+' findings). Amounts are counted once per record. Check your downloads.'+(session.precision?.length?' Also download the approved amount adjustments.':'');setTimeout(()=>URL.revokeObjectURL(u),10000)}
$('download-top').onclick=()=>{$('download-menu').open=false;download()};$('download-evidence').onclick=download;
async function downloadXlsx(){
 if(!session||$('download-xlsx').disabled)return;
 const snapshot=session,rows=evidenceRows(),{verdict,totals}=snapshot.result;
 const summary=[['Field','Value'],['Verdict',verdict],['Amount meaning',AMOUNT_BASES[getMap('original').basis]],['Original file',input.original.name],['Original worksheet',snapshot.layouts?.original?.sheet??'CSV'],['Report file',input.report.name],['Report worksheet',snapshot.layouts?.report?.sheet??'CSV'],['Original rows',String(totals.source.count)],['Report rows',String(totals.report.count)],['Original total (paise)',String(totals.source.total??'Not available')],['Report total (paise)',String(totals.report.total??'Not available')],['Net difference (paise)',totals.source.total===null||totals.report.total===null?'Not available':String(totals.report.total-totals.source.total)],['Findings',String(findings.length)],['Reviewed',String(reviewed.size)],['Note','Amounts are integer paise; more than 15 digits remain exact text. Each record difference appears only once. Reviewed does not mean corrected.']];
 $('download-xlsx').disabled=$('download-top-xlsx').disabled=true;$('download-summary').textContent='Preparing Excel…';$('download-status').textContent='Preparing Excel report locally…';
 try{
  if(snapshot.precision?.length)summary.push(['Approved amount adjustments',String(snapshot.precision.length)]);
  const {result}=await job({type:'xlsx-evidence',rows,summary,precision:snapshot.precision?.length?precisionRows(snapshot.precision):[]},40000);
  if(session!==snapshot)return;
  const u=URL.createObjectURL(new Blob([result],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=el('a');
  a.href=u;a.download='export-replay-findings.xlsx';a.hidden=true;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),10000);
  $('download-status').textContent='Excel report prepared. Check your downloads.';
 }catch(e){if(session===snapshot)$('download-status').textContent=e.message}
 finally{$('download-xlsx').disabled=$('download-top-xlsx').disabled=false;$('download-summary').textContent='Download report ↓'}
}
$('download-xlsx').onclick=downloadXlsx;$('download-top-xlsx').onclick=()=>{$('download-menu').open=false;downloadXlsx()};
function chooseQuery(){if(!session)return;const q=session.result.queries[Number($('query-choice').value)];$('verified-sql').textContent=q.sql;$('query').value=q.sql}
$('query-choice').onchange=chooseQuery;
$('run-query').onclick=async()=>{if(!session)return;const now=++queryEpoch;$('run-query').disabled=true;$('query-status').textContent='Running locally…';$('query-result').replaceChildren();try{const r=await job({type:'query',database:session.result.database,sql:$('query').value},7000);if(now!==queryEpoch)return;table($('query-result'),r.result.columns,r.result.values.map(row=>row.map(v=>v===null?'NULL':String(v))));$('query-status').textContent=r.result.values.length+' rows'+(r.result.truncated?' (first 100)':'');}catch(e){if(now===queryEpoch)$('query-status').textContent=e.message}finally{$('run-query').disabled=false}};
page(location.hash==='#workspace'?'workspace':'home');
