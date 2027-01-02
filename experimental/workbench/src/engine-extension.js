// Experimental local draft. All parsing and verification execute in the worker.
function csvRecords(buffer, role) {
 if (buffer.byteLength > FREE_BYTES) throw Error(role+": max 5,000,000 bytes per file.");
 let text; try {text=new TextDecoder("utf-8",{fatal:true}).decode(buffer)} catch {throw Error(role+": invalid UTF-8 CSV.")}
 const records=parseCSV(text);
 if(!records.length||records[0].line!==1)throw Error(role+": header required on line 1.");
 const header=records.shift().fields;
 if(header.length<3||header.length>128||header.some(x=>!x.trim())||new Set(header).size!==header.length)throw Error(role+": headers must be non-empty, unique, and contain 3–128 columns.");
 if(!records.length)throw Error(role+": no data rows.");
 for(const row of records)if(row.fields.length!==header.length)throw Error(role+": wrong number of columns on line "+row.line+".");
 return {header,records};
}
function mappedRows(buffer, mapping, role) {
 const {header,records}=csvRecords(buffer,role);return mapRecords(header,records,mapping,role);
}
function mapRecords(header,records,mapping,role){
 const cols=['id','date','amount',...(mapping.scope?['scope']:[])].map(k=>header.indexOf(mapping[k]));
 if(cols.some(i=>i<0)||new Set(cols).size!==cols.length)throw Error(role+": confirm three distinct required columns and a separate optional scope.");
 return records.map(({fields,line})=>{
  const rawId=fields[cols[0]], date=day(fields[cols[1]].trim()), amount=paise(fields[cols[2]].trim());
  let id=rawId;
  if(!id.trim()||id.includes("\0")||Array.from(id).length>256)throw Error(role+": invalid ID on line "+line+".");
  if(mapping.scope){
   const scope=fields[cols[3]];
   if(!scope.trim()||scope.includes("\0"))throw Error(role+": invalid scope on line "+line+".");
   id=JSON.stringify([scope,rawId]);
   if(Array.from(id).length>256)throw Error(role+": composite ID exceeds 256 characters on line "+line+".");
  }
  // This draft deliberately rejects invalid rows rather than suggesting a false clean result.
  if(date===null)throw Error(role+": invalid YYYY-MM-DD date on line "+line+".");
  if(amount===null)throw Error(role+": unsupported INR amount on line "+line+". Use non-negative decimal amounts with at most 2 decimal places.");
  return {id,line,date,paise:amount};
 });
}
function compareMapped(SQL, sourceBuffer, reportBuffer, sourceMap, reportMap) {
 const scoped=Boolean(sourceMap.scope);
 if(scoped!==Boolean(reportMap.scope))throw Error('Choose a scope column in both files or neither.');
 const source=mappedRows(sourceBuffer,sourceMap,'Original');
 const report=mappedRows(reportBuffer,reportMap,'Report');
 return {result:compare(SQL,source,report,true),source,report,scoped};
}
async function fileRows(file,layout,map,role,precision){
 const bytes=await file.arrayBuffer();
 if(layout?.format==='xlsx')return mappedXlsxRows(await readXlsx(bytes),layout,map,role,precision);
 if(layout?.format!=='csv'&&layout!==undefined)throw Error('Unsupported file format.');
 return mappedRows(bytes,map,role);
}
const sqliteReady=initSqlJs({wasmBinary:sqliteWasmBytes});
// Only this worker can approve its own bound, already validated comparison.
let awaitingPrecision=null;
function publishComparison(SQL,prepared){
 const {source,report,scoped,layouts,precision}=prepared;
 self.postMessage({progress:'Matching records and amounts…'});
 const comparison={result:compare(SQL,source,report,true),source,report,scoped,layouts,precision};
 self.postMessage({ok:true,...comparison},[comparison.result.database.buffer]);
}
self.onmessage=async({data})=>{try{
 if(data.type==='approve-precision'){
   const prepared=awaitingPrecision;awaitingPrecision=null;
   if(!prepared||JSON.stringify(data.approvedPrecision)!==JSON.stringify(prepared.precision))throw Error('Precision review changed or expired. Compare the files again.');
   publishComparison(await sqliteReady,prepared);return;
 }
 awaitingPrecision=null;

 if(data.type==='xlsx-evidence'){
   const result=evidenceWorkbook(data.rows,data.summary,data.precision);self.postMessage({ok:true,result},[result]);return;
 }
 if(data.type==='xlsx-discover'){
   self.postMessage({progress:'Checking Excel file…'});const book=await readXlsx(await data.file.arrayBuffer());self.postMessage({progress:'Finding rows and columns…'});self.postMessage({ok:true,result:discoverXlsx(book,data.sheet)});return;
 }
 if(data.type==='xlsx-list'){
   const book=await readXlsx(await data.file.arrayBuffer());self.postMessage({ok:true,result:xlsxSheets(book)});return;
 }
 if(data.type==='inspect'&&data.layout?.format==='xlsx'){
   const result=xlsxPreview(await readXlsx(await data.file.arrayBuffer()),data.layout);self.postMessage({ok:true,result});return;
 }
 if(data.type==='inspect'){
   self.postMessage({progress:'Reading rows and columns…'});const {header,records}=csvRecords(await data.file.arrayBuffer(),data.role);
   self.postMessage({ok:true,result:{header,rows:records.slice(0,5),count:records.length}});return;
 }
 const SQL=await sqliteReady;
 if(data.type==='compare'){
   requireComparableBasis(data.sourceMap.basis,data.reportMap.basis);
   const scoped=Boolean(data.sourceMap.scope);
   if(scoped!==Boolean(data.reportMap.scope))throw Error('Choose a scope column in both files or neither.');
   const precision=[];
   self.postMessage({progress:'Checking original file…'});
   const source=await fileRows(data.source,data.layouts?.original,data.sourceMap,'Original',precision);
   self.postMessage({progress:'Checking report file…'});
   const report=await fileRows(data.report,data.layouts?.report,data.reportMap,'Report',precision);
   const prepared={source,report,scoped,layouts:data.layouts,precision};
   if(precision.length){awaitingPrecision=prepared;self.postMessage({ok:true,precisionReview:precision});return;}
   publishComparison(SQL,prepared);return;
 }
 if(data.type==='query'){self.postMessage({ok:true,result:inspectSQL(SQL,data.database,data.sql)});return;}
 throw Error("Unknown action.");
}catch(e){self.postMessage({ok:false,error:String(e.message||e)})}};
