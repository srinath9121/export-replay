const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const vendor=path.join(__dirname,'vendor'),src=path.join(__dirname,'src');
const XLSX=require(path.join(vendor,'xlsx-0.20.3-mini.min.js'));
const init=require(path.join(vendor,'sql-wasm.js'));
const wasm=vm.runInNewContext(fs.readFileSync(path.join(vendor,'sql-wasm-bytes.js'),'utf8')+'\nsqliteWasmBytes',{Uint8Array,atob});
const code=['recipe.js','engine.js','xlsx-adapter.js','engine-extension.js'].map(f=>fs.readFileSync(path.join(src,f),'utf8').split('const sqliteReady=')[0]).join('\n');
const e=vm.runInNewContext(code+'\n({readXlsx,xlsxSheets,xlsxPreview,discoverXlsx,mappedXlsxRows,mappedRows,compare,createRecipe,validateRecipe,checkXlsxArchive})',{XLSX,Blob,DecompressionStream,TextDecoder,Uint8Array,Uint32Array,DataView,Date,BigInt,Error,Array,Map,Set,Number});
const layout={format:'xlsx',sheet:'Invoices',headerRow:2};
const m={id:'invoice_id',date:'invoice_date',amount:'invoice_amount',scope:'supplier_id',basis:'gross'};
const headers=['supplier_id','invoice_id','invoice_date','invoice_amount'];
function rewriteSheet(buffer,oldText,newText,part='xl/worksheets/sheet1.xml'){
 const output=execFileSync('python',['-c',`import io,sys,zipfile
original=io.BytesIO(sys.stdin.buffer.read())
out=io.BytesIO()
with zipfile.ZipFile(original) as src,zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as dst:
 for item in src.infolist():
  data=src.read(item.filename)
  if item.filename==sys.argv[3]:
   before=sys.argv[1].encode();after=sys.argv[2].encode();assert before in data
   data=data.replace(before,after,1)
  dst.writestr(item.filename,data)
sys.stdout.buffer.write(out.getvalue())`,oldText,newText,part],{input:Buffer.from(buffer)});
 return output.buffer.slice(output.byteOffset,output.byteOffset+output.byteLength);
}
function workbook(rows,modify=()=>{},compressed=true){
 const wb=XLSX.utils.book_new(),ws=XLSX.utils.aoa_to_sheet([['Invoice Register'],headers,...rows]);
 modify(ws,wb);XLSX.utils.book_append_sheet(wb,ws,'Invoices');
 XLSX.utils.book_append_sheet(wb,XLSX.utils.aoa_to_sheet([['Not selected']]),'Other');
 const bytes=XLSX.write(wb,{type:'array',bookType:'xlsx',compression:compressed});
 return bytes;
}
(async()=>{
 const SQL=await init({wasmBinary:wasm});
 const rows=[['SUP-A','0007','2026-12-08',118],['SUP-B','0007','2026-12-08',500.01]];
 const a=await e.readXlsx(workbook(rows)), b=await e.readXlsx(workbook([rows[0],['SUP-B','0007','2026-12-08',500.02]],()=>{},false));
 assert.deepEqual(Array.from(e.xlsxSheets(a),s=>s.name),['Invoices','Other']);
 // A multi-sheet workbook requires an explicit choice; a single clean sheet does not.
 assert.equal(e.discoverXlsx(a).preview,undefined);
 const selected=e.discoverXlsx(a,'Invoices');assert.equal(selected.layout.headerRow,2);assert.equal(selected.preview.count,2);
 function singleSheet(values){const wb=XLSX.utils.book_new();XLSX.utils.book_append_sheet(wb,XLSX.utils.aoa_to_sheet(values),'Orders');return wb}
 const clean=e.discoverXlsx(singleSheet([headers,...rows]));assert.equal(clean.layout.headerRow,1);assert.equal(clean.preview.count,2);
 assert.equal(e.discoverXlsx(singleSheet([rows[0],headers,...rows])).preview,undefined);
 assert.equal(e.discoverXlsx(singleSheet([['supplier','ref','when','sum'],...rows])).preview,undefined);
 const ambiguousHeaders=e.discoverXlsx(singleSheet([['supplier_id','invoice_id','invoice_date','invoice_amount','amount'],['SUP-A','0007','2026-12-08',118,118]]));assert.equal(ambiguousHeaders.preview,undefined);
 const hiddenOnly=singleSheet([headers,...rows]);hiddenOnly.Workbook={Sheets:[{Hidden:1}]};assert.equal(e.discoverXlsx(hiddenOnly).preview,undefined);

 assert.equal(e.xlsxPreview(a,layout).rows[0].line,3);
 const ar=e.mappedXlsxRows(a,layout,m,'Original'),br=e.mappedXlsxRows(b,layout,m,'Report');
 assert.equal(ar[0].id,JSON.stringify(['SUP-A','0007']));
 const verified=e.compare(SQL,ar,br,true);
 assert.equal(verified.verdict,'FAIL');assert.equal(verified.counts['Amount changed'],1);assert.equal(verified.totals.report.total-verified.totals.source.total,1n);
 const csv=Buffer.from(headers.join(',')+'\nSUP-A,0007,2026-12-08,118\nSUP-B,0007,2026-12-08,500.01\n');
 assert.equal(e.compare(SQL,e.mappedRows(csv,m,'CSV'),ar,true).verdict,'PASS');
 const d=await e.readXlsx(workbook([['SUP-A',7,46364,118]],ws=>{ws.B3.z='0000';ws.C3.z='yyyy-mm-dd'}));
 const dr=e.mappedXlsxRows(d,layout,m,'Original');
 assert.equal(dr[0].id,JSON.stringify(['SUP-A','0007']));assert.equal(dr[0].date,'2026-12-08');
 const formula=await e.readXlsx(workbook(rows,ws=>{ws.D3.f='1+1';ws.D3.v=2}));
 assert.throws(()=>e.mappedXlsxRows(formula,layout,m,'Formula'),/Formula/);
 const error=await e.readXlsx(workbook(rows,ws=>{ws.D3={t:'e',v:7}}));
 assert.throws(()=>e.mappedXlsxRows(error,layout,m,'Error'),/Unsupported cell type/);
 const ambiguous=await e.readXlsx(workbook(rows,ws=>{ws.C3={t:'n',v:46364,z:'General'}}));
 assert.throws(()=>e.mappedXlsxRows(ambiguous,layout,m,'Date'),/Ambiguous Excel date/);
 for(const format of ['hh:mm','[h]:mm:ss']){
  const time=await e.readXlsx(workbook(rows,ws=>{ws.C3={t:'n',v:46364,z:format}}));
  assert.throws(()=>e.mappedXlsxRows(time,layout,m,'Time'),/date/i);
 }
 const hiddenPrecision=await e.readXlsx(rewriteSheet(workbook(rows,ws=>{ws.D3.z='0.00'}),'<v>118</v>','<v>118.000000000000001</v>'));
 assert.throws(()=>e.mappedXlsxRows(hiddenPrecision,layout,m,'Original',[]),/Invoices!D3.*precision/);
 const centArtifact=await e.readXlsx(rewriteSheet(workbook([['SUP-A','0007','2026-12-08',99.99]],ws=>{ws.D3.z='0.00'}),'<v>99.99</v>','<v>99.98999999999999</v>'));
 assert.throws(()=>e.mappedXlsxRows(centArtifact,layout,m,'Original'),/Invoices!D3.*precision/);
 const adjustments=[],normalized=e.mappedXlsxRows(centArtifact,layout,m,'Original',adjustments);
 assert.equal(normalized[0].paise,9999n);assert.equal(adjustments.length,1);assert.equal(adjustments[0].raw,'99.98999999999999');assert.equal(adjustments[0].proposed,'99.99');
 const different=await e.readXlsx(workbook([['SUP-A','0007','2026-12-08',100.00]]));
 assert.equal(e.compare(SQL,normalized,e.mappedXlsxRows(different,layout,m,'Report'),true).totals.report.total-normalized[0].paise,1n);
 const outside=await e.readXlsx(rewriteSheet(workbook(rows),'<v>118</v>','<v>118.001</v>'));
 assert.throws(()=>e.mappedXlsxRows(outside,layout,m,'Original',[]),/unsupported INR amount/);
 const other=await e.readXlsx(rewriteSheet(workbook(rows),'</row>','<c r="B1"><v>99.98999999999999</v></c></row>','xl/worksheets/sheet2.xml'));
 assert.equal(e.mappedXlsxRows(other,layout,m,'Original',[]).length,2);
 const uncertainId=await e.readXlsx(rewriteSheet(workbook([['SUP-A',7,'2026-12-08',118]],ws=>{ws.B3.z='0000'}),'<v>7</v>','<v>7.000000000000001</v>'));
 assert.throws(()=>e.mappedXlsxRows(uncertainId,layout,m,'Original',[]),/Invoices!B3.*precision/);

 await assert.rejects(()=>e.readXlsx(workbook([['SUP-A','_x0037_','2026-12-08',118]])),/escape/i);
 await assert.rejects(()=>e.readXlsx(rewriteSheet(workbook(rows),'<sheetData>','<sheetFormatPr defaultRowHeight="15" zeroHeight="1"/><sheetData>')),/zero.height/i);
 await assert.rejects(()=>e.readXlsx(rewriteSheet(workbook(rows),'<row r="3">','<row r="3" ht="0" customHeight="1">')),/zero.height/i);
 const hidden=await e.readXlsx(workbook(rows,ws=>{ws['!rows']=[];ws['!rows'][2]={hidden:true}}));
 assert.throws(()=>e.xlsxPreview(hidden,layout),/hidden rows/);
 const merged=await e.readXlsx(workbook(rows,ws=>{ws['!merges']=[XLSX.utils.decode_range('A1:D1')]}));
 assert.throws(()=>e.xlsxPreview(merged,layout),/Merged/);
 await assert.rejects(()=>e.readXlsx(new ArrayBuffer(100)),/archive/);
 const damaged=workbook(rows,()=>{},false);new Uint8Array(damaged)[80]^=1;
 await assert.rejects(()=>e.readXlsx(damaged));
 // Falsifying both ZIP size fields may never bypass actual expanded-byte checks.
 function mutateDeclaredSize(size){
  const data=workbook(rows,()=>{},true),view=new DataView(data);
  const end=data.byteLength-22,central=view.getUint32(end+16,true),local=view.getUint32(central+42,true);
  view.setUint32(central+24,size,true);view.setUint32(local+22,size,true);return data;
 }
 await assert.rejects(()=>e.readXlsx(mutateDeclaredSize(1)),/expanded|archive/i);
 await assert.rejects(()=>e.readXlsx(mutateDeclaredSize(16_000_001)),/16 MB/i);
 // The actual row count must distinguish valid large workbooks from corruption.
 const bounded=await e.readXlsx(workbook(rows));bounded.Sheets.Invoices['!ref']='A1:D50003';
 assert.throws(()=>e.xlsxPreview(bounded,layout),/50,001 data rows; the limit is 50,000/);
 // Exercise the real worker protocol with exact inputs and a counted read.
 const workerCode=['recipe.js','engine.js','xlsx-adapter.js','engine-extension.js'].map(f=>fs.readFileSync(path.join(src,f),'utf8')).join('\n');
 let reply,reads=0;const self={postMessage:value=>{if(!value.progress)reply=value}};
 vm.runInNewContext(workerCode,{self,initSqlJs:()=>Promise.resolve(SQL),sqliteWasmBytes:[],XLSX,Blob,DecompressionStream,TextDecoder,Uint8Array,Uint32Array,DataView,Date,BigInt,Error,Array,Map,Set,Number});
 const bytes=rewriteSheet(workbook([['SUP-A','0007','2026-12-08',99.99]],ws=>{ws.D3.z='0.00'}),'<v>99.99</v>','<v>99.98999999999999</v>');
 const request={type:'compare',source:{arrayBuffer:async()=>{reads++;return bytes}},report:{arrayBuffer:async()=>{reads++;return workbook([['SUP-A','0007','2026-12-08',100.00]])}},sourceMap:m,reportMap:m,layouts:{original:layout,report:layout},approvedPrecision:adjustments};
 await self.onmessage({data:{type:'approve-precision',approvedPrecision:adjustments}});assert.equal(reply.ok,false);
 await self.onmessage({data:request});assert.equal(reply.precisionReview.length,1);assert.equal(reads,2);assert.equal(reply.result,undefined);
 await self.onmessage({data:{type:'approve-precision',approvedPrecision:[{...reply.precisionReview[0],proposed:'100.00'}]}});assert.equal(reply.ok,false);
 await self.onmessage({data:{type:'approve-precision',approvedPrecision:adjustments}});assert.equal(reply.ok,false);
 await self.onmessage({data:request});const approved=reply.precisionReview;assert.equal(reads,4);
 await self.onmessage({data:{type:'approve-precision',approvedPrecision:approved}});assert.equal(reply.result.totals.report.total-reply.result.totals.source.total,1n);assert.equal(reads,4);
 await self.onmessage({data:{type:'approve-precision',approvedPrecision:approved}});assert.equal(reply.ok,false);
 const external=workbook(rows,ws=>{ws.A3.l={Target:'https://example.invalid/'}});
 await assert.rejects(()=>e.readXlsx(external),/external link/i);
 const mixed={original:layout,report:{format:'csv'}},pairHeaders={original:headers,report:headers},maps={original:m,report:m};
 const recipe=e.createRecipe(pairHeaders,maps,mixed);
 assert.equal(recipe.version,2);assert.doesNotThrow(()=>e.validateRecipe(recipe,pairHeaders,mixed));
 assert.throws(()=>e.validateRecipe(recipe,pairHeaders,{...mixed,original:{...layout,headerRow:1}}),/header row changed/);
 assert.throws(()=>e.validateRecipe(recipe,pairHeaders,{...mixed,original:{...layout,sheet:'Other'}}),/worksheet/);
 assert.throws(()=>e.validateRecipe(e.createRecipe(pairHeaders,maps),pairHeaders,mixed),/File type/);
 console.log('XLSX archive, provenance, CSV parity, formula, date, hidden/merged, mixed recipe checks passed.');
})().catch(e=>{console.error(e);process.exitCode=1});
