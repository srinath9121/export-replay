const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path'),vm=require('node:vm');
const d=path.join(__dirname,'src'),vendor=path.join(__dirname,'vendor');
const init=require(path.join(vendor,'sql-wasm.js'));
const wasm=vm.runInNewContext(fs.readFileSync(path.join(vendor,'sql-wasm-bytes.js'),'utf8')+'\nsqliteWasmBytes',{Uint8Array,atob});
const source=fs.readFileSync(path.join(d,'engine.js'),'utf8')+'\n'+fs.readFileSync(path.join(d,'engine-extension.js'),'utf8').split('const sqliteReady=')[0]+'\n({csvRecords,mappedRows,compare,inspectSQL,FREE_BYTES,parseCSV,compareMapped})';
const e=vm.runInNewContext(source,{TextDecoder,Date,BigInt,Error,Uint8Array,Number,Array,Map,Set});
const toBytes=s=>Buffer.from(s,'utf8');
const m={id:'order_id',date:'order_date',amount:'order_total_inr'},mr={id:'reference',date:'date',amount:'amount'};
const header='order_id,order_date,order_total_inr\n',rh='reference,date,amount\n';
const map=(csv,mapping=m)=>e.mappedRows(toBytes(csv),mapping,'test');
(async()=>{
 const SQL=await init({wasmBinary:wasm});
 let a=header+'00101,2026-12-08,500\n00102,2026-12-08,525\n00103,2026-12-08,525\n00104,2026-12-08,100.01\n';
 let b=rh+'00101,2026-12-08,500\n00102,2026-12-08,525\n00102,2026-12-08,525\n00104,2026-12-08,100.02\n';
 let x=e.compare(SQL,map(a),map(b,mr),true);
 assert.equal(x.verdict,'FAIL');assert.equal(x.counts.Missing,1);assert.equal(x.counts.Duplicate,1);assert.equal(x.counts['Amount changed'],1);assert.equal(x.totals.report.total-x.totals.source.total,1n);assert.equal(x.findings.find(f=>f.kind==='Missing').id,'00103');
 assert.equal(e.compare(SQL,map(a),map(a),true).verdict,'PASS');
 assert.equal(e.compare(SQL,map(a),map(a.replace('2026-12-08,500','2026-12-09,500')),true).verdict,'INCOMPLETE');
 assert.throws(()=>map(header+'a,2026-12-08,1.001\n'),/unsupported INR/);
 assert.throws(()=>map(header+'a,2026-02-30,1\n'),/invalid YYYY/);
 assert.throws(()=>map(header+'abc"de,2026-12-08,1\n'),/Unexpected quote/);
 assert.throws(()=>map(header+'a,2026-12-08,1,2\n'),/wrong number/);
 assert.throws(()=>map(header),/no data/);
 assert.throws(()=>map(header+'a,2026-12-08,1\n',{id:'order_id',date:'order_id',amount:'order_total_inr'}),/three distinct/);
 assert.throws(()=>e.csvRecords(new Uint8Array(e.FREE_BYTES+1),'test'),/max/);
 assert.throws(()=>e.csvRecords(new Uint8Array([255,255]),'test'),/invalid UTF/);
 assert.throws(()=>e.inspectSQL(SQL,x.database,'DELETE FROM source'),/SELECT/);
 assert.throws(()=>e.inspectSQL(SQL,x.database,'SELECT 1; DELETE FROM source'),/Only one query/);
 assert.equal(e.inspectSQL(SQL,x.database,'SELECT order_id FROM source EXCEPT SELECT order_id FROM report').values[0][0],'00103');
 const multiline=map(header+'"a\nb",2026-12-08,1\nc,2026-12-08,2\n');
 assert.equal(multiline[0].line,2);assert.equal(multiline[1].line,4);
 // Composite identity: same invoice from two suppliers is legitimate.
 const sh='supplier,order_id,order_date,order_total_inr\n', scoped={...m,scope:'supplier'};
 const scopedSource=sh+'A,1042,2026-12-08,10.00\nB,1042,2026-12-08,20.00\n';
 const scopedReport=sh+'B,1042,2026-12-08,20.00\nA,1042,2026-12-08,10.00\n';
 const sr=map(scopedSource,scoped), rr=map(scopedReport,scoped);
 assert.equal(e.compare(SQL,sr,rr,true).verdict,'PASS','Scope must distinguish identical invoice IDs');
 assert.equal(e.compare(SQL,map(scopedSource),map(scopedReport),true).counts.Duplicate,2,'Single-ID mode is unchanged');
 const scopedChanged=e.compare(SQL,sr,map(scopedReport.replace('20.00','20.01'),scoped),true);
 assert.equal(scopedChanged.counts['Amount changed'],1);
 assert.equal(scopedChanged.findings[0].id,JSON.stringify(['B','1042']));
 assert.equal(scopedChanged.findings[0].source[0].line,3);
 assert.equal(scopedChanged.findings[0].report[0].line,2);
 assert.equal(scopedChanged.totals.report.total-scopedChanged.totals.source.total,1n);
 assert.equal(e.inspectSQL(SQL,scopedChanged.database,"SELECT json_extract(order_id, '$[0]') FROM source WHERE line_no=3").values[0][0],'B');
 const mapped=e.compareMapped(SQL,toBytes(scopedSource),toBytes(scopedReport.replaceAll('supplier','vendor')),scoped,{...scoped,scope:'vendor'});
 assert.equal(mapped.scoped,true);assert.equal(mapped.result.verdict,'PASS');
 const scopedDuplicate=e.compare(SQL,sr,map(scopedReport+'A,1042,2026-12-08,10.00\n',scoped),true);
 assert.equal(scopedDuplicate.counts.Duplicate,1);
 assert.equal(scopedDuplicate.counts.Missing,0);
 const collision=map(sh+'A|B,C,2026-12-08,1\nA,B|C,2026-12-08,1\n',scoped);
 assert.notEqual(collision[0].id,collision[1].id);
 assert.throws(()=>map(sh+',1042,2026-12-08,10\n',scoped),/invalid scope/i);
 assert.throws(()=>map(scopedSource,{...m,scope:'order_id'}),/distinct/i);
 assert.throws(()=>e.compareMapped(SQL,toBytes(scopedSource),toBytes(scopedReport),scoped,m),/both files/i);

 // 100 orders near maximum allowed amount, single paisa delta preserved.
 const big=Array.from({length:100},(_,i)=>'B'+i+',2026-12-08,999999999999.98').join('\n')+'\n';
 const big2=big.replace('999999999999.98','999999999999.99');
 let huge=e.compare(SQL,map(header+big),map(header+big2),true);
 assert.equal(huge.totals.report.total-huge.totals.source.total,1n);assert.equal(huge.counts['Amount changed'],1);
 const items=Array.from({length:10000},(_,i)=>'K'+i+',2026-12-08,10.00').join('\n')+'\n';
 const shifted=items.replace('K456,2026-12-08,10.00','K455,2026-12-08,10.00');
 const start=performance.now();const many=e.compare(SQL,map(header+items),map(header+shifted),true);
 assert.equal(many.counts.Missing,1);assert.equal(many.counts.Duplicate,1);assert.equal(many.totals.report.total-many.totals.source.total,0n);
 // A record can have multiple findings, but its monetary difference must be counted once.
 const original=map(header+'A,2026-12-08,1.00\nA,2026-12-08,1.00\n');
 const report=map(header+'A,2026-12-08,1.00\nA,2026-12-08,1.50\n');
 const duplicates=e.compare(SQL,original,report,true);
 assert.equal(duplicates.findings.length,2);
 const ui=fs.readFileSync(path.join(d,'ui.js'),'utf8');
 const exportCode=ui.slice(ui.indexOf('function csvCell('),ui.indexOf("$('download-top').onclick="));
 let exported;
 vm.runInNewContext(exportCode+'\ndownload();',{
  session:{},findings:duplicates.findings.map((f,i)=>({...f,key:'f'+i})),
  records:[{id:'A',source:original,report,impact:50n}],
  input:{original:{name:'original.csv'},report:{name:'report.csv'}},reviewed:new Set(),
  total:rs=>rs.reduce((sum,r)=>sum+r.paise,0n),
  Blob,URL:{createObjectURL:b=>{exported=b;return 'blob:fixture'},revokeObjectURL(){}},
  el:()=>({click(){},remove(){}}),document:{body:{append(){}}},
  $:()=>({}),setTimeout(){}
 });
 const csv=(await exported.text()).split('\r\n').filter(Boolean).map(line=>line.slice(1,-1).split('","'));
 assert.equal(csv.length,3);
 for(const [column,expected] of [[7,200n],[8,250n],[9,50n]]){
   assert.equal(csv.slice(1).reduce((sum,r)=>sum+BigInt(r[column]||'0'),0n),expected,'A record amount must not be repeated for each finding');
   assert.equal(csv[2][column],'','Second finding must carry evidence without repeating record totals');
 }
 // Scoped CSV keeps the canonical pair plus separate scope and invoice fields.
 const csvScoped=map(sh+'=supplier,+1042,2026-12-08,10\n',scoped);
 const csvOther=map(sh+'=supplier,+1042,2026-12-08,10.01\n',scoped);
 const scopedEvidence=e.compare(SQL,csvScoped,csvOther,true);
 vm.runInNewContext(exportCode+'\ndownload();',{
  session:{scoped:true},findings:scopedEvidence.findings.map((f,i)=>({...f,key:'f'+i})),
  records:[{id:csvScoped[0].id,source:csvScoped,report:csvOther,impact:1n}],
  input:{original:{name:'original.csv'},report:{name:'report.csv'}},reviewed:new Set(),
  total:rs=>rs.reduce((sum,r)=>sum+r.paise,0n),Blob,
  URL:{createObjectURL:b=>{exported=b;return 'blob:fixture'},revokeObjectURL(){}},
  el:()=>({click(){},remove(){}}),document:{body:{append(){}}},$:()=>({}),setTimeout(){}
 });
 const cells=e.parseCSV(await exported.text()).map(row=>row.fields);
 assert.deepEqual(Array.from(cells[0].slice(-2)),['scope_id','invoice_id']);
 assert.deepEqual(Array.from(cells[1].slice(-2)),["'=supplier","'+1042"]);
 assert.equal(cells[1][0],JSON.stringify(['=supplier','+1042']));
 assert.equal(cells[1][9],'1');

 // Harmless formula-like strings, including Unicode variants, stay text in evidence CSV.
 const cell=vm.runInNewContext(exportCode+'\ncsvCell');
 for(const value of ['=1+1','+1+1','-1+1','@SUM(1,1)','＝1+1','＋1+1','－1+1','＠SUM(1,1)','\t=1+1','\r=1+1','\n=1+1','  =1+1']){
   assert.equal(e.parseCSV(cell(value))[0].fields[0],"'"+value,'Unsafe spreadsheet prefix: '+JSON.stringify(value));
 }
 assert.equal(e.parseCSV(cell('A,"=1+1"'))[0].fields[0],'A,"=1+1"','Quoted content cannot create another cell');
 assert.equal(e.parseCSV(cell('-25',true))[0].fields[0],'-25','Validated negative paise remains numeric');
 // Arbitrary queries cannot alter the verified snapshot even with leading WITH.
 const before=Buffer.from(x.database);
 assert.throws(()=>e.inspectSQL(SQL,x.database,'WITH c AS (SELECT 1) DELETE FROM source'),/readonly|read.only/i);
 assert.throws(()=>e.inspectSQL(SQL,x.database,'SELECT 1; SELECT 2'),/Only one query/);
 assert.equal(e.inspectSQL(SQL,x.database,'WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<101) SELECT x FROM n').values.length,100);
 assert.deepEqual(Buffer.from(x.database),before,'SQL editor must not mutate verified snapshot');

 // The public synthetic CA pilot must keep its independently specified four findings.
 const demo=path.resolve(__dirname,'../../vercel-demo/public/samples');
 const aPilot=fs.readFileSync(path.join(demo,'ca-pilot-original.csv'),'utf8');
 const bPilot=fs.readFileSync(path.join(demo,'ca-pilot-report.csv'),'utf8');
 // The built-in browser example uses exactly the same checked public fixtures.
 const embedded=vm.runInNewContext(ui.slice(ui.indexOf('const invoiceSource='),ui.indexOf('function reset(){'))+'\n;({invoiceSource,invoiceReport})');
 assert.equal(embedded.invoiceSource,aPilot.replace(/\r\n/g,'\n'));
 assert.equal(embedded.invoiceReport,bPilot.replace(/\r\n/g,'\n'));
 const pilot=e.compareMapped(SQL,toBytes(embedded.invoiceSource),toBytes(embedded.invoiceReport),{id:'invoice_id',scope:'supplier_id',date:'invoice_date',amount:'invoice_amount'},{id:'reference',scope:'vendor_id',date:'date',amount:'amount'}).result;
 assert.equal(pilot.verdict,'FAIL');
 assert.equal(pilot.findings.length,4);
 assert.equal(pilot.totals.source.total,209999n);assert.equal(pilot.totals.report.total,210000n);
 for(const [kind,id,sourceLines,reportLines] of [
   ['Missing',['SUP-C','0007'],[4],[]],['Extra',['SUP-F','NEW'],[],[7]],['Duplicate',['SUP-D','1043'],[5],[4,5]],['Amount changed',['SUP-B','1042'],[3],[2]]
 ]){
   const found=pilot.findings.find(f=>f.kind===kind&&f.id===JSON.stringify(id));
   assert.ok(found,kind);assert.deepEqual(Array.from(found.source,r=>r.line),sourceLines);assert.deepEqual(Array.from(found.report,r=>r.line),reportLines);
 }

 console.log('All engine assertions passed. 10,000-row fixture fell through to FAIL with equal totals; '+Math.round(performance.now()-start)+'ms on cloud CPU (not user hardware).');
})();
