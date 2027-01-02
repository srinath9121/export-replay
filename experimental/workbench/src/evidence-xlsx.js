// Generate an Excel report from the verified snapshot; never recalculate or create formulas.
const EVIDENCE_XLSX_LIMITS={rows:150000,cells:1000000,chars:16000000};
function evidenceWorkbook(rows,summary,precision=[]){
 if(!Array.isArray(precision)||precision.some(r=>!Array.isArray(r)||r.length!==3)||precision.length>100001||!Array.isArray(rows)||!rows.length||!Array.isArray(summary)||summary.length>30||rows.length>EVIDENCE_XLSX_LIMITS.rows)throw Error('Excel evidence is too large. Download the CSV report instead.');
 const headers=rows[0],width=headers.length,expected=['record_id','finding','role','original_file','report_file','original_lines','report_lines','original_amount_paise','report_amount_paise','difference_paise','review_status'];
 if(width<expected.length||width>expected.length+4||expected.some((h,i)=>headers[i]!==h)||rows.length*width+precision.length*3>EVIDENCE_XLSX_LIMITS.cells)throw Error('Excel evidence exceeds the cell limit or has invalid headers. Download CSV instead.');
 let chars=0;
 for(const row of [...rows,...summary,...precision]){
  if(!Array.isArray(row)||row.some(x=>typeof x!=='string'))throw Error('Invalid report data.');
  for(const text of row){if(/_x[0-9a-f]{4}_/i.test(text))throw Error('Evidence contains an ambiguous OOXML escape sequence. Download CSV instead.');chars+=text.length;if(text.length>32767||chars>EVIDENCE_XLSX_LIMITS.chars)throw Error('Excel evidence exceeds text limits. Download CSV instead.');}
 }
 if(rows.some(row=>row.length!==width)||summary.some(row=>row.length!==2))throw Error('Invalid report dimensions.');
 const data=rows.map((row,i)=>row.map((text,j)=>{
  if(i>0&&j>=7&&j<=9&&text!==''){
   // Excel preserves 15 significant decimal digits. Larger exact values stay text.
   if(!/^-?\d+$/.test(text))throw Error('Invalid integer-paise amount.');
   if(text.replace('-','').length<=15)return Number(text);
  }
  return text;
 }));
 const book=XLSX.utils.book_new(),findings=XLSX.utils.aoa_to_sheet(data),overview=XLSX.utils.aoa_to_sheet(summary);
 findings['!cols']=headers.map(h=>({wch:h.includes('file')||h.includes('record_id')?28:h.includes('paise')?22:18}));
 overview['!cols']=[{wch:30},{wch:66}];
 XLSX.utils.book_append_sheet(book,overview,'Summary');XLSX.utils.book_append_sheet(book,findings,'Findings');
 if(precision.length)XLSX.utils.book_append_sheet(book,XLSX.utils.aoa_to_sheet(precision),'Amount adjustments');
 return XLSX.write(book,{bookType:'xlsx',type:'array',compression:true});
}
