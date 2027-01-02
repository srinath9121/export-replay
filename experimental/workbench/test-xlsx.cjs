const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const vendor=path.join(__dirname,'vendor'),src=path.join(__dirname,'src');
const XLSX=require(path.join(vendor,'xlsx-0.20.3-mini.min.js'));
const init=require(path.join(vendor,'sql-wasm.js'));
const wasm=vm.runInNewContext(fs.readFileSync(path.join(vendor,'sql-wasm-bytes.js'),'utf8')+'\nsqliteWasmBytes',{Uint8Array,atob});
const code=['recipe.js','engine.js','xlsx-adapter.js','engine-extension.js'].map(f=>fs.readFileSync(path.join(src,f),'utf8').split('const sqliteReady=')[0]).join('\n');
const e=vm.runInNewContext(code+'\n({readXlsx,xlsxSheets,xlsxPreview,mappedXlsxRows,mappedRows,compare,createRecipe,validateRecipe,checkXlsxArchive})',{XLSX,Blob,DecompressionStream,TextDecoder,Uint8Array,Uint32Array,DataView,Date,BigInt,Error,Array,Map,Set,Number});
const layout={format:'xlsx',sheet:'Invoices',headerRow:2};
const m={id:'invoice_id',date:'invoice_date',amount:'invoice_amount',scope:'supplier_id',basis:'gross'};
const headers=['supplier_id','invoice_id','invoice_date','invoice_amount'];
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
 await assert.rejects(()=>e.readXlsx(mutateDeclaredSize(16_000_001)),/archive/i);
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
