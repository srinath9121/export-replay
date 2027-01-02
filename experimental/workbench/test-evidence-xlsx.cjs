const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const XLSX=require('./vendor/xlsx-0.20.3-mini.min.js');
const write=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'src/evidence-xlsx.js'),'utf8')+'\nevidenceWorkbook',{XLSX});
const headers=['record_id','finding','role','original_file','report_file','original_lines','report_lines','original_amount_paise','report_amount_paise','difference_paise','review_status','original_sheet','report_sheet','scope_id','invoice_id'];
const rows=[headers,['=danger','Amount changed','both','+a.xlsx','-b.xlsx','3','4','10000','10001','1','Reviewed','@Sheet','=1+1','SUP-001','0007'],['0001','Duplicate','report','a','b','2','2;3','999999999999999999','999999999999999998','-1','Not reviewed','','','@SUP','001'],['0001','Duplicate','original','a','b','2;3','2','','','','Not reviewed','','','@SUP','001']];
const summary=[['Field','Value'],['Verdict','FAIL'],['Difference (paise)','0']];
const wb=XLSX.read(write(rows,summary),{cellFormula:true});
assert.deepEqual(wb.SheetNames,['Summary','Findings']);
const w=wb.Sheets.Findings;
for(const [cell,text] of [['A2','=danger'],['D2','+a.xlsx'],['E2','-b.xlsx'],['L2','@Sheet'],['M2','=1+1'],['O2','0007'],['A3','0001'],['N3','@SUP'],['H3','999999999999999999'],['O3','001']]){
 assert.equal(w[cell].v,text);assert.equal(w[cell].t,'s');assert.equal(w[cell].f,undefined);
}
assert.equal(w.J2.t,'n');assert.equal(w.J2.v,1);assert.equal(w.J3.v,-1);
assert.equal(w.H4?.v??'','');assert.equal(w.J4?.v??'','');
for(const sheet of Object.values(wb.Sheets))for(const cell of Object.values(sheet))assert.equal(cell?.f,undefined);
assert.equal(XLSX.read(write([headers],[['Field','Value'],['Verdict','PASS']])).Sheets.Findings['!ref'],'A1:O1');
assert.throws(()=>write([headers,rows[1].map((x,i)=>i===9?'1.2':x)],summary),/integer/);
assert.throws(()=>write([headers,rows[1].map((x,i)=>i===0?'_x0037_':x)],summary),/escape/i);
assert.throws(()=>write([headers,rows[1].map((x,i)=>i===0?'a'.repeat(32768):x)],summary),/text limits/);
const adjusted=XLSX.read(write(rows,summary,[['cell','stored_amount','approved_amount'],['Original / Invoices!D3','99.98999999999999','99.99']]));
assert.equal(adjusted.Sheets['Amount adjustments'].B2.v,'99.98999999999999');
assert.equal(adjusted.Sheets['Amount adjustments'].B2.t,'s');
console.log('XLSX evidence roundtrip, exact large amounts, literal formula-looking text, no findings and invalid values passed.');
