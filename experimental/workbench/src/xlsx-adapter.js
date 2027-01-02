// XLSX ingestion is isolated in the local worker. SheetJS CE is vendored and pinned.
const XLSX_LIMITS={expanded:32_000_000,entry:16_000_000,entries:512,cells:1_000_000};
const zipCRC=Uint32Array.from({length:256},(_,i)=>{for(let j=0;j<8;j++)i=(i>>>1)^((i&1)?0xedb88320:0);return i>>>0});
function zipError(){throw Error('Unsupported or corrupt XLSX archive. Save a plain, unencrypted .xlsx file.')}
// Inspect source XML before SheetJS converts numeric tokens to JavaScript Numbers.
function xmlValue(text){
 return text.replace(/&(#x[0-9a-f]+|#[0-9]+|amp|lt|gt|quot|apos);/gi,(all,key)=>{
  if(key[0]==='#'){const n=key[1].toLowerCase()==='x'?parseInt(key.slice(2),16):Number(key.slice(1));if(!Number.isInteger(n)||n<0||n>0x10ffff)zipError();return String.fromCodePoint(n)}
  return {amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"}[key.toLowerCase()];
 });
}
function decimalIdentity(token){
 const m=/^([+-]?)([0-9]*)(?:\.([0-9]*))?(?:[eE]([+-]?[0-9]+))?$/.exec(token);
 if(!m||!(m[2]||m[3])||token.length>256)return null;
 const frac=m[3]??'',exponent=Number(m[4]??0);
 if(!Number.isSafeInteger(exponent)||Math.abs(exponent)>1000)return null;
 let digits=(m[2]+frac).replace(/^0+/,'');if(!digits)return '0';
 const stripped=digits.replace(/0+$/,'');
 if(stripped.length>15)return null;
 return (m[1]==='-'?'-':'')+stripped+'e'+(exponent-frac.length+digits.length-stripped.length);
}
// A raw decimal is authoritative; do not trust a rounded JavaScript Number.
function exactNumeric(raw){
 const identity=decimalIdentity(raw);
 return identity!==null&&Number.isFinite(Number(raw))&&identity===decimalIdentity(String(Number(raw)));
}
function precisionError(location,raw){
 throw Error(location+': '+raw+' has unsupported numeric precision. Export the exact value as text, or correct the amount in Excel.');
}
// Permit a narrow, explicit REVIEW of near-paisa artifacts in two-decimal amount
// cells. This is not evidence of the intended value. Keep sub-paisa values and
// near-exact values for binary-exact quarter-rupees blocked.
function proposedPaisa(raw,cell){
 if(!/^(?:0|#,##0)\.00$/.test(cell.z||'')||!/^\d{1,12}\.\d{3,20}$/.test(raw))return null;
 const [whole,frac]=raw.split('.'),scale=10n**BigInt(frac.length),value=BigInt(whole+frac),unit=scale/100n;
 const cents=(value+unit/2n)/unit,delta=value-cents*unit,absolute=delta<0n?-delta:delta;
 if(!absolute||absolute*10000000000000000n>value*2n)return null;
 const normalized=(cents/100n)+'.'+(cents%100n).toString().padStart(2,'0');
 // Whole and quarter rupees are exactly representable in binary; do not
 // treat extra digits around them as a decimal representation artifact.
 if(paise(normalized)===null||cents%25n===0n)return null;
 return normalized;
}

function xmlAttribute(attributes,name){
 const match=new RegExp('(?:^|\\s)'+name+'\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\')','i').exec(attributes);
 return match?xmlValue(match[1]??match[2]):null;
}
function validateWorksheetXml(content){
 const numeric=new Map(),seen=new Set();
 // Explicitly refuse visibility settings that the parser may otherwise omit.
 for(const hit of content.matchAll(/<(?:[\w.-]+:)?(sheetFormatPr|row|col)\b([^>]*)>/gi)){
  const kind=hit[1].toLowerCase(),attrs=hit[2],zero=xmlAttribute(attrs,'zeroHeight');
  const height=xmlAttribute(attrs,kind==='sheetformatpr'?'defaultRowHeight':'ht'),width=xmlAttribute(attrs,kind==='sheetformatpr'?'defaultColWidth':'width');
  if((kind==='sheetformatpr'&&zero!==null&&!/^(?:0|false)$/i.test(zero))||(height!==null&&Number(height)===0)||(width!==null&&Number(width)===0))throw Error('XLSX zero-height rows or zero-width columns are unsupported. Unhide and export values.');
 }
 for(const hit of content.matchAll(/<(?:[\w.-]+:)?c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:[\w.-]+:)?c\s*>)/gi)){
  const type=xmlAttribute(hit[1],'t'),body=hit[2]??'',address=xmlAttribute(hit[1],'r');
  if(!address||!/^[A-Z]{1,3}[1-9][0-9]{0,6}$/.test(address)||seen.has(address))zipError();
  seen.add(address);
  if(type!==null&&type!=='n')continue;
  const raw=/<(?:[\w.-]+:)?v\b[^>]*>([\s\S]*?)<\/(?:[\w.-]+:)?v\s*>/i.exec(body);
  if(raw&&raw[1].trim()){
   const token=xmlValue(raw[1]).trim();
   if(token.length>256||!Number.isFinite(Number(token))||!/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(token))zipError();
   numeric.set(address,token);
  }
 }
 return numeric;
}
function calendarDateFormat(format){
 const clean=format.replace(/"[^"]*"|\\.|_.|\*./g,'').toLowerCase();
 if(/\[[hms]+\]/.test(clean)||/;/.test(clean))return false;
 const tokens=clean.replace(/\[[^\]]*\]/g,'');
 return XLSX.SSF.is_date(format)&&/y/.test(tokens)&&/m/.test(tokens)&&/d/.test(tokens)&&!/[hs]|am\/pm|a\/p/.test(tokens);
}
async function checkXlsxArchive(buffer){
 const b=new Uint8Array(buffer),v=new DataView(buffer),u16=i=>v.getUint16(i,true),u32=i=>v.getUint32(i,true);
 if(b.length>FREE_BYTES||b.length<22)zipError();
 let end=-1;for(let i=b.length-22;i>=Math.max(0,b.length-65557);i--)if(u32(i)===0x06054b50&&i+22+u16(i+20)===b.length){end=i;break}
 if(end<0||u16(end+4)||u16(end+6)||u16(end+8)!==u16(end+10))zipError();
 const count=u16(end+10),size=u32(end+12),central=u32(end+16);
 if(!count||count>XLSX_LIMITS.entries||central+size!==end)zipError();
 const entries=[],names=new Set(),dec=new TextDecoder('utf-8',{fatal:true}),rawSheets=new Map();let workbookXml='',relationshipsXml='';let cursor=central,expanded=0;
 for(let n=0;n<count;n++){
  if(cursor+46>end||u32(cursor)!==0x02014b50)zipError();
  const flags=u16(cursor+8),method=u16(cursor+10),crc=u32(cursor+16),compressed=u32(cursor+20),length=u32(cursor+24),nl=u16(cursor+28),extra=u16(cursor+30),comment=u16(cursor+32),start=u32(cursor+42);
  const next=cursor+46+nl+extra+comment;
  if(!nl||next>end||u16(cursor+34)||flags&~0x0806||![0,8].includes(method)||start+30>central||u32(start)!==0x04034b50)zipError();
  const name=dec.decode(b.subarray(cursor+46,cursor+46+nl));
  if(name.startsWith('/')||name.includes('\\')||name.includes('\0')||name.split('/').some((p,i,a)=>p==='..'||p==='.'||(!p&&i<a.length-1))||names.has(name.toLowerCase()))zipError();
  names.add(name.toLowerCase());
  if(/(?:^|\/)(?:vbaproject|externallinks|encryptedpackage|encryptioninfo)|\.bin$/i.test(name))throw Error('Macros, encrypted files and external workbook links are unsupported.');
  const localName=u16(start+26),localExtra=u16(start+28),data=start+30+localName+localExtra;
  if(data+compressed>central||flags!==u16(start+6)||method!==u16(start+8)||crc!==u32(start+14)||compressed!==u32(start+18)||length!==u32(start+22)||localName!==nl||dec.decode(b.subarray(start+30,start+30+localName))!==name)zipError();
  if(length>XLSX_LIMITS.entry)throw Error('This Excel file has an expanded worksheet or internal part larger than 16 MB. Export only the needed columns as CSV or a smaller workbook.');
  expanded+=length;if(expanded>XLSX_LIMITS.expanded)throw Error('This Excel file expands beyond 32 MB in total. Export only the needed columns as CSV or a smaller workbook.');
  entries.push({name,start,data,compressed,length,method,crc});cursor=next;
 }
 if(cursor!==end||!['[content_types].xml','_rels/.rels','xl/workbook.xml'].every(x=>names.has(x)))zipError();
 entries.sort((a,b)=>a.start-b.start);let offset=0;
 for(const e of entries){if(e.start!==offset)zipError();offset=e.data+e.compressed}
 if(offset!==central)zipError();
 for(const e of entries){
  let length=0,crc=0xffffffff;const xml=/\.(?:xml|rels)$/i.test(e.name),chunks=[];
  function consume(chunk){
   length+=chunk.length;if(length>e.length||length>XLSX_LIMITS.entry)throw Error('XLSX expanded content exceeds its declared limit.');
   for(const x of chunk)crc=(crc>>>8)^zipCRC[(crc^x)&255];
   if(xml)chunks.push(chunk);
  }
  if(e.method===0)consume(b.subarray(e.data,e.data+e.compressed));
  else{
   const reader=new Blob([b.subarray(e.data,e.data+e.compressed)]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
   try{while(true){const {done,value}=await reader.read();if(done)break;consume(value)}}catch(err){await reader.cancel().catch(()=>{});throw err}
  }
  if(length!==e.length||((crc^0xffffffff)>>>0)!==e.crc)zipError();
  if(xml){
   const xmlBytes=new Uint8Array(length);let at=0;for(const chunk of chunks){xmlBytes.set(chunk,at);at+=chunk.length}
   const content=dec.decode(xmlBytes);
   if(/_x[0-9a-f]{4}_/i.test(xmlValue(content)))throw Error('XLSX contains a potentially ambiguous OOXML escape sequence. Export values as CSV.');
   if(/<!\s*(?:DOCTYPE|ENTITY)\b|<!\[CDATA\[|\bTargetMode\s*=|vbaProject|<Override[^>]*macroEnabled/i.test(content))throw Error('Unsupported XML, macro or external link in XLSX.');
   if(/^xl\/worksheets\/[^/]+\.xml$/i.test(e.name)||/<(?:[\w.-]+:)?worksheet\b/i.test(content))rawSheets.set(e.name,validateWorksheetXml(content));
   if(e.name==='xl/workbook.xml')workbookXml=content;
   if(e.name==='xl/_rels/workbook.xml.rels')relationshipsXml=content;
   if(e.name==='[Content_Types].xml'){
    if(!content.includes('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'))zipError();
    // Every worksheet part must use the standard path covered by the XML preflight.
    for(const hit of content.matchAll(/<(?:[\w.-]+:)?Override\b([^>]*)>/gi)){
     const type=xmlAttribute(hit[1],'ContentType'),part=xmlAttribute(hit[1],'PartName');
     if(type==='application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml'&&(!part||!/^\/xl\/worksheets\/[^/]+\.xml$/i.test(part)))zipError();
    }
   }
  }
 }
 // Associate raw values using the actual workbook relationship, not sheet order.
 const targets=new Map(),byName=new Map(),used=new Set();
 for(const hit of relationshipsXml.matchAll(/<(?:[\w.-]+:)?Relationship\b([^>]*)>/g)){
  const id=xmlAttribute(hit[1],'Id'),type=xmlAttribute(hit[1],'Type'),target=xmlAttribute(hit[1],'Target');
  if(!id||targets.has(id))zipError();
  targets.set(id,{type,target});
 }
 for(const hit of workbookXml.matchAll(/<(?:[\w.-]+:)?sheet\b([^>]*)>/g)){
  const name=xmlAttribute(hit[1],'name'),id=xmlAttribute(hit[1],'r:id'),rel=targets.get(id);
  if(!name||byName.has(name)||rel?.type!=='http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet'||!rel.target)zipError();
  const path=rel.target.startsWith('/')?rel.target.slice(1):'xl/'+rel.target;
  if(!rawSheets.has(path)||used.has(path))zipError();
  used.add(path);byName.set(name,{id,values:rawSheets.get(path)});
 }
 if(!byName.size)zipError();
 return byName;
}
async function readXlsx(buffer){
 const rawSheets=await checkXlsxArchive(buffer);
 const book=XLSX.read(new Uint8Array(buffer),{type:'array',cellFormula:true,cellNF:true,cellText:true,cellHTML:false,cellStyles:true,cellDates:false,sheetStubs:true});
 if(!book.SheetNames.length||book.SheetNames.length>128)throw Error('XLSX must contain 1–128 worksheets.');
 if(book.SheetNames.length!==rawSheets.size||book.SheetNames.some((name,i)=>!rawSheets.has(name)||rawSheets.get(name).id!==book.Workbook?.Sheets?.[i]?.id))zipError();
 book.replayRaw=rawSheets;
 return book;
}
function xlsxSheets(book){return book.SheetNames.map((name,i)=>({name,hidden:Boolean(book.Workbook?.Sheets?.[i]?.Hidden)}))}
function blankCell(cell){return !cell||cell.t==='z'||cell.v===undefined||cell.v===null||cell.v===''}
function xlsxCellValue(cell,kind,line,book,raw,location,review){
 if(cell?.f!==undefined||cell?.F!==undefined)throw Error('Formula in mapped field on worksheet row '+line+'. Export values only.');
 if(raw!==undefined){
  if(cell?.t!=='n'||!Number.isFinite(cell.v)||Number(raw)!==cell.v)precisionError(location,raw);
  if(!exactNumeric(raw)){
   const proposed=kind==='amount'&&review?proposedPaisa(raw,cell):null;
   if(proposed===null)precisionError(location,raw);
   review.push({location,raw,proposed});
   return proposed;
  }
 }
 if(blankCell(cell))return '';
 if(cell.t==='s'||cell.t==='str')return String(cell.v);
 if(cell.t!=='n'||!Number.isFinite(cell.v)||raw===undefined)throw Error('Unsupported cell type on worksheet row '+line+'.');
 if(kind==='date'){
  if(!calendarDateFormat(cell.z||'')||!Number.isInteger(cell.v)||cell.v===60&&!book.Workbook?.WBProps?.date1904)throw Error('Ambiguous Excel date on worksheet row '+line+'. Use an ISO date or a date-only cell.');
  const d=XLSX.SSF.parse_date_code(cell.v,{date1904:Boolean(book.Workbook?.WBProps?.date1904)});
  if(!d)return '';
  return String(d.y).padStart(4,'0')+'-'+String(d.m).padStart(2,'0')+'-'+String(d.d).padStart(2,'0');
 }
 if(kind==='id'||kind==='scope'){
  if(!Number.isSafeInteger(cell.v)||cell.v<0||String(cell.v).length>15||!(/^(?:General|0+)$/i.test(cell.z||'General')))throw Error('Ambiguous numeric ID on worksheet row '+line+'. Export identifiers as text.');
  const formatted=cell.w??String(cell.v);if(!/^\d+$/.test(formatted))throw Error('Ambiguous numeric ID on worksheet row '+line+'.');
  return formatted;
 }
 if(XLSX.SSF.is_date(cell.z||'')||/%/.test(cell.z||''))throw Error('Amount cell has a date or percentage format on worksheet row '+line+'.');
 return String(cell.v);
}
function xlsxTable(book,layout){
 const info=xlsxSheets(book).find(s=>s.name===layout.sheet);
 if(!info||info.hidden||!Object.hasOwn(book.Sheets,layout.sheet))throw Error('Choose a visible worksheet.');
 const sheet=book.Sheets[layout.sheet],headerRow=layout.headerRow;
 if(!sheet?.['!ref']||!Number.isInteger(headerRow)||headerRow<1)throw Error('Choose a valid worksheet header row.');
 const range=XLSX.utils.decode_range(sheet['!ref']);
 // Refuse a misleading declared range rather than silently dropping a populated cell.
 for(const address of Object.keys(sheet).filter(k=>!k.startsWith('!'))){const pos=XLSX.utils.decode_cell(address);if(pos.r<range.s.r||pos.r>range.e.r||pos.c<range.s.c||pos.c>range.e.c)throw Error('Worksheet has cells outside its declared range. Export a clean values-only sheet.');}
 if(range.s.c<0||range.e.r>=1_048_576||headerRow-1<range.s.r||headerRow-1>=range.e.r)throw Error('Selected worksheet has no data below the header or an invalid range.');
 const width=range.e.c-range.s.c+1,count=range.e.r-headerRow+1;
 if(range.e.c>=128)throw Error('Selected worksheet extends beyond column 128. Export only the needed columns.');
 if(count>MAX_ROWS)throw Error('Selected worksheet has '+count.toLocaleString('en-IN')+' data rows; the limit is 50,000. Export a smaller complete comparison period.');
 if(width<3)throw Error('Choose a worksheet with at least three columns: ID, date and amount.');
 if(width*(count+1)>XLSX_LIMITS.cells)throw Error('Selected worksheet exceeds the 1,000,000-cell limit. Export only needed columns.');
 if(sheet['!merges']?.length||sheet['!rows']?.some((r,i)=>i>=headerRow-1&&(r?.hidden||r?.hpt===0||r?.hpx===0))||sheet['!cols']?.some(c=>c?.hidden||c?.width===0))throw Error('Merged cells, hidden rows or hidden columns are unsupported. Export visible, unmerged values.');
 const address=(r,c)=>XLSX.utils.encode_cell({r,c:range.s.c+c});
 const get=(r,c)=>sheet[address(r,c)];
 const header=Array.from({length:width},(_,c)=>{const cell=get(headerRow-1,c);return cell?.t==='s'&&cell.f===undefined&&cell.F===undefined?String(cell.v):''});
 if(header.some(x=>!x.trim())||new Set(header).size!==header.length)throw Error('Worksheet headers must be non-empty unique text values.');
 return {header,count,get,address,first:headerRow,last:range.e.r};
}
function xlsxPreview(book,layout){
 const t=xlsxTable(book,layout),rows=[];
 for(let r=t.first;r<=Math.min(t.first+4,t.last);r++)rows.push({line:r+1,fields:t.header.map((_,c)=>{const x=t.get(r,c);return x?.f!==undefined||x?.F!==undefined?'[Formula]':x?.w??(blankCell(x)?'':String(x.v))})});
 return {header:t.header,count:t.count,rows};
}
// Suggest a layout only with a unique visible sheet and recognizable header.
// Never search past a populated table row: doing so could discard actual records.
function discoverXlsx(book,chosenSheet){
 const sheets=xlsxSheets(book),visible=sheets.filter(s=>!s.hidden);
 if(!visible.length)return {sheets,reason:'No visible worksheets. Unhide a sheet and save again.'};
 if(!chosenSheet&&visible.length!==1)return {sheets,reason:'Choose the worksheet containing the records.'};
 const name=chosenSheet||visible[0].name;
 if(!visible.some(s=>s.name===name))return {sheets,reason:'Choose a visible worksheet.'};
 const sheet=book.Sheets[name];
 if(!sheet?.['!ref'])return {sheets,sheet:name,reason:'Worksheet has no data.'};
 const range=XLSX.utils.decode_range(sheet['!ref']);
 if(range.e.c>=128)return {sheets,sheet:name,reason:'Worksheet extends beyond column 128. Export only the needed columns.'};
 // A short blank/title-only preamble is allowed, and disclosed in the UI.
 for(let row=range.s.r;row<=Math.min(range.e.r,19);row++){
  const cells=Array.from({length:range.e.c-range.s.c+1},(_,i)=>sheet[XLSX.utils.encode_cell({r:row,c:range.s.c+i})]);
  const populated=cells.filter(c=>!blankCell(c)||c?.f!==undefined||c?.F!==undefined);
  if(!populated.length)continue;
  if(populated.length===1&&populated[0].t==='s'&&populated[0].f===undefined&&populated[0].F===undefined)continue;
  const header=cells.map(c=>c?.t==='s'&&c.f===undefined&&c.F===undefined?String(c.v):'');
  if(header.some(h=>!h.trim())||new Set(header).size!==header.length||!['id','date','amount'].every(f=>suggestedColumn(header,f)))break;
  const layout={format:'xlsx',sheet:name,headerRow:row+1};
  try{return {sheets,sheet:name,layout,preview:xlsxPreview(book,layout)}}catch(e){return {sheets,sheet:name,reason:String(e.message||e)}}
 }
 return {sheets,sheet:name,reason:'Could not identify an unambiguous header. Choose its row and preview.'};
}
function mappedXlsxRows(book,layout,mapping,role,review){
 const t=xlsxTable(book,layout),names=['id','date','amount',...(mapping.scope?['scope']:[])],cols=names.map(k=>t.header.indexOf(mapping[k]));
 if(cols.some(i=>i<0)||new Set(cols).size!==cols.length)throw Error(role+': confirm three distinct required columns and a separate optional scope.');
 const records=[];
 for(let r=t.first;r<=t.last;r++){
  const line=r+1,values=cols.map((c,i)=>{
   const addr=t.address(r,c),raw=book.replayRaw?.get(layout.sheet)?.values.get(addr);
   return xlsxCellValue(t.get(r,c),names[i],line,book,raw,role+' / '+layout.sheet+'!'+addr,review);
  });
  records.push({line,fields:values});
 }
 return mapRecords(names.map(k=>mapping[k]),records,mapping,role);
}
