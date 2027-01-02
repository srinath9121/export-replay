// Cross-check the real Python app and bundled browser SQLite on identical CSVs.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const assert = require('node:assert/strict'), {spawnSync} = require('node:child_process');
const d = path.join(__dirname, 'src'), vendor = path.join(__dirname, 'vendor');
const init = require(path.join(vendor, 'sql-wasm.js'));
const wasm = vm.runInNewContext(fs.readFileSync(path.join(vendor,'sql-wasm-bytes.js'),'utf8')+'\nsqliteWasmBytes',{Uint8Array,atob});
const code = fs.readFileSync(path.join(d,'engine.js'),'utf8')+'\n'+fs.readFileSync(path.join(d,'engine-extension.js'),'utf8').split('const sqliteReady=')[0]+'\n({mappedRows,compare,FREE_BYTES})';
const e = vm.runInNewContext(code,{TextDecoder,Date,BigInt,Error,Uint8Array,Number,Array,Map,Set});
const mapping = {id:'order_id',date:'order_date',amount:'order_total_inr'};
const map = (text,scoped=false) => e.mappedRows(Buffer.from(text,'utf8'),scoped?{...mapping,scope:'supplier'}:mapping,'Parity');
const h = 'order_id,order_date,order_total_inr\n';
const row = (id, amount='10.00', date='2026-12-08') => id+','+date+','+amount+'\n';
const cases = [];
const add = (name, source, report, verdict, scoped=false) => cases.push({name,source,report,verdict,scoped});
add('exact cents and reordered rows', h+row('001','0.10')+row('002','999999999999.98'), h+row('002','999999999999.99')+row('001','0.09'), 'FAIL');
add('zero-net trap', h+row('1')+row('2'), h+row('1')+row('1'), 'FAIL');
add('strict IDs and Unicode', h+row('001')+row('#1042')+row('INV/45')+row('café'), h+row('1')+row('1042')+row('inv-45')+row('cafe\u0301'), 'FAIL');
add('duplicates on both sides', h+row('A','1')+row('A','1'), h+row('A','1')+row('A','1.50'), 'FAIL');
add('same ID different date', h+row('A','10','2026-12-08'), h+row('A','10','2026-12-09'), 'INCOMPLETE');
add('clean reordered', h+row('002','1')+row('001','0'), h+row('001','0.00')+row('002','1.0'), 'PASS');
add('BOM, CRLF, blank lines and quoted multiline ID', '\uFEFF'+h.replace(/\n/g,'\r\n')+'\r\n"a\r\nb",2026-12-08,1\r\n"INV""45",2026-12-08,2\r\n', h+row('"INV""45"','2')+row('"a\r\nb"','1.01'), 'FAIL');
add('date lower bound and leap year', h+row('A','1','0001-01-01')+row('B','1','2024-02-29'), h+row('B','1','2024-02-29')+row('A','1','0001-01-01'), 'PASS');
const sh='supplier,'+h;
add('scoped reordered',sh+'A,'+row('1042','10')+'B,'+row('1042','20'),sh+'B,'+row('1042','20')+'A,'+row('1042','10'),'PASS',true);
add('scoped changed and duplicate',sh+'A,'+row('1042','10')+'B,'+row('1042','20')+'C,'+row('1042','30'),sh+'B,'+row('1042','20.01')+'A,'+row('1042','10')+'A,'+row('1042','10'),'FAIL',true);
add('scope delimiter collision and original lines',sh+'A|B,'+row('C')+'\nA,'+row('B|C'),sh+'A,'+row('B|C')+'A|B,'+row('C','10.01'),'FAIL',true);
// Seeded mixed cases are reproducible, not probabilistic production logic.
let seed=20270102;
function rand(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0; return (seed>>>8)%n;}
for(let i=0;i<24;i++){
  const a=[],b=[];
  for(let j=0;j<25;j++){
    const id='ID-'+j, cents=rand(100000);
    const amount=(v)=>Math.floor(v/100)+'.'+String(v%100).padStart(2,'0');
    a.push(row(id,amount(cents)));
    const change=rand(6);
    if(change!==0)b.push(row(id,amount(cents+(change===1?1:0))));
    if(change===2)b.push(row(id,amount(cents)));
    if(change===3)b.push(row('EXTRA-'+j,amount(cents)));
  }
  add('seeded '+i,h+a.join(''),h+b.reverse().join(''),'FAIL');
}
const large=h+Array.from({length:50000},(_,i)=>row('L'+i,'999999999999.98')).join('');
add('50,000 rows, maximum-scale exact paise',large,large.replace('999999999999.98','999999999999.99'),'FAIL');
 // Exactly 5,000,000 UTF-8 bytes, each field below Python's own parser cap.
 const header='order_id,order_date,order_total_inr,note\n';
 const base=Array.from({length:100},(_,i)=>'B'+i+',2026-12-08,1,'+'x'.repeat(49000)+'\n');
 let padded=header+base.join('');
 const extra=e.FREE_BYTES-Buffer.byteLength(padded);
 // Spread the remaining padding across two rows, keeping both under the Python cap.
 base[0]=base[0].slice(0,-1)+'x'.repeat(Math.floor(extra/2))+'\n';
 base[1]=base[1].slice(0,-1)+'x'.repeat(Math.ceil(extra/2))+'\n';
 padded=header+base.join('');
 assert.equal(Buffer.byteLength(padded),e.FREE_BYTES);
 assert.equal(map(padded).length,100);
 add('exact 5,000,000-byte input', padded, padded, 'PASS');
 assert.throws(()=>map(padded+'\n'),/5,000,000/);

(async()=>{
 const SQL=await init({wasmBinary:wasm});
 const proc=spawnSync(process.env.PYTHON||'python',[path.join(__dirname,'parity-reference.py')],{
   input:JSON.stringify(cases),encoding:'utf8',maxBuffer:32*1024*1024
 });
 assert.equal(proc.status,0,proc.error?.message||proc.stderr);
 const reference=JSON.parse(proc.stdout);
 for(const [i,c] of cases.entries()){
   const r=e.compare(SQL,map(c.source,c.scoped),map(c.report,c.scoped),true);
   const side=rows=>({count:rows.length,lines:rows.slice(0,6).map(x=>x.line)});
   const comparable={
     verdict:r.verdict,counts:r.counts,compared:r.compared,skipped:r.skipped,
     totals:Object.fromEntries(Object.entries(r.totals).map(([k,v])=>[k,{count:v.count,total:v.total?.toString()??null}])),
     findings:r.findings.map(f=>({kind:f.kind,id:f.id,role:f.role,source:side(f.source),report:side(f.report)})),
     finding_count:r.findings.length
   };
   const sortFindings=x=>x.findings.sort((a,b)=>JSON.stringify([a.kind,a.id,a.role]).localeCompare(JSON.stringify([b.kind,b.id,b.role])));
   sortFindings(comparable);sortFindings(reference[i]);
   assert.equal(r.verdict,c.verdict,c.name+' expected verdict');
   assert.deepEqual(JSON.parse(JSON.stringify(comparable)),reference[i],c.name);
   if(c.name.startsWith('50,000 rows')) { assert.equal(r.totals.report.total-r.totals.source.total,1n); assert.equal(r.counts['Amount changed'],1); }
 }
 // Browser deliberately rejects these before comparison, unlike the optional Python amount check.
 for(const invalid of [h+row('A','1.001'),h+row('A','-1'),h+row('A','1','2026-02-30'),h]){
   assert.throws(()=>map(invalid));
 }
 assert.throws(()=>map(large+row('overflow')), /50,000/);
 console.log(cases.length+' shared Python/browser comparisons matched; 50,000-row and 5,000,000-byte exact boundaries passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
