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
 const {header,records}=csvRecords(buffer,role);
 const cols=['id','date','amount'].map(k=>header.indexOf(mapping[k]));
 if(cols.some(i=>i<0)||new Set(cols).size!==3)throw Error(role+": confirm three distinct columns.");
 return records.map(({fields,line})=>{
  const id=fields[cols[0]], date=day(fields[cols[1]].trim()), amount=paise(fields[cols[2]].trim());
  if(!id.trim()||id.includes("\0")||Array.from(id).length>256)throw Error(role+": invalid ID on line "+line+".");
  // This draft deliberately rejects invalid rows rather than suggesting a false clean result.
  if(date===null)throw Error(role+": invalid YYYY-MM-DD date on line "+line+".");
  if(amount===null)throw Error(role+": unsupported INR amount on line "+line+". Use non-negative decimal amounts with at most 2 decimal places.");
  return {id,line,date,paise:amount};
 });
}
const sqliteReady=initSqlJs({wasmBinary:sqliteWasmBytes});
self.onmessage=async({data})=>{try{
 if(data.type==='inspect'){
   const {header,records}=csvRecords(await data.file.arrayBuffer(),data.role);
   self.postMessage({ok:true,result:{header,rows:records.slice(0,5),count:records.length}});return;
 }
 const SQL=await sqliteReady;
 if(data.type==='compare'){
   const source=mappedRows(await data.source.arrayBuffer(),data.sourceMap,'Original');
   const report=mappedRows(await data.report.arrayBuffer(),data.reportMap,'Report');
   const result=compare(SQL,source,report,true);
   self.postMessage({ok:true,result,source,report},[result.database.buffer]);return;
 }
 if(data.type==='query'){self.postMessage({ok:true,result:inspectSQL(SQL,data.database,data.sql)});return;}
 throw Error("Unknown action.");
}catch(e){self.postMessage({ok:false,error:String(e.message||e)})}};
