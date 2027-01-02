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
function requireExactNumericXml(token){
 const raw=xmlValue(token).trim(),identity=decimalIdentity(raw);
 if(identity===null||!Number.isFinite(Number(raw))||identity!==decimalIdentity(String(Number(raw))))throw Error('XLSX numeric precision or formatting is unsupported. Export exact values as text.');
}
function xmlAttribute(attributes,name){
 const match=new RegExp('(?:^|\\s)'+name+'\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\')','i').exec(attributes);
 return match?xmlValue(match[1]??match[2]):null;
}
function validateWorksheetXml(content){
 // Explicitly refuse visibility settings that the parser may otherwise omit.
 for(const hit of content.matchAll(/<(?:[\w.-]+:)?(sheetFormatPr|row|col)\b([^>]*)>/gi)){
  const kind=hit[1].toLowerCase(),attrs=hit[2],zero=xmlAttribute(attrs,'zeroHeight');
  const height=xmlAttribute(attrs,kind==='sheetformatpr'?'defaultRowHeight':'ht'),width=xmlAttribute(attrs,kind==='sheetformatpr'?'defaultColWidth':'width');
  if((kind==='sheetformatpr'&&zero!==null&&!/^(?:0|false)$/i.test(zero))||(height!==null&&Number(height)===0)||(width!==null&&Number(width)===0))throw Error('XLSX zero-height rows or zero-width columns are unsupported. Unhide and export values.');
 }
 for(const hit of content.matchAll(/<(?:[\w.-]+:)?c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:[\w.-]+:)?c\s*>)/gi)){
  const type=xmlAttribute(hit[1],'t'),body=hit[2]??'';
  if(type!==null&&type!=='n')continue;
  const raw=/<(?:[\w.-]+:)?v\b[^>]*>([\s\S]*?)<\/(?:[\w.-]+:)?v\s*>/i.exec(body);
  if(raw&&raw[1].trim())requireExactNumericXml(raw[1]);
 }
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
 const entries=[],names=new Set(),dec=new TextDecoder('utf-8',{fatal:true});let cursor=central,expanded=0;
 for(let n=0;n<count;n++){
  if(cursor+46>end||u32(cursor)!==0x02014b50)zipError();
  const flags=u16(cursor+8),method=u16(cursor+10),crc=u32(cursor+16),compressed=u32(cursor+20),length=u32(cursor+24),nl=u16(cursor+28),extra=u16(cursor+30),comment=u16(cursor+32),start=u32(cursor+42);
  const next=cursor+46+nl+extra+comment;
  if(!nl||next>end||u16(cursor+34)||flags&~0x0806||![0,8].includes(method)||length>XLSX_LIMITS.entry||start+30>central||u32(start)!==0x04034b50)zipError();
  const name=dec.decode(b.subarray(cursor+46,cursor+46+nl));
  if(name.startsWith('/')||name.includes('\\')||name.includes('\0')||name.split('/').some((p,i,a)=>p==='..'||p==='.'||(!p&&i<a.length-1))||names.has(name.toLowerCase()))zipError();
  names.add(name.toLowerCase());
  if(/(?:^|\/)(?:vbaproject|externallinks|encryptedpackage|encryptioninfo)|\.bin$/i.test(name))throw Error('Macros, encrypted files and external workbook links are unsupported.');
  const localName=u16(start+26),localExtra=u16(start+28),data=start+30+localName+localExtra;
  if(data+compressed>central||flags!==u16(start+6)||method!==u16(start+8)||crc!==u32(start+14)||compressed!==u32(start+18)||length!==u32(start+22)||localName!==nl||dec.decode(b.subarray(start+30,start+30+localName))!==name)zipError();
  expanded+=length;if(expanded>XLSX_LIMITS.expanded)throw Error('XLSX expanded content exceeds 32 MB.');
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
   if(/^xl\/worksheets\/[^/]+\.xml$/i.test(e.name)||/<(?:[\w.-]+:)?worksheet\b/i.test(content))validateWorksheetXml(content);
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
}
async function readXlsx(buffer){
 await checkXlsxArchive(buffer);
 const book=XLSX.read(new Uint8Array(buffer),{type:'array',cellFormula:true,cellNF:true,cellText:true,cellHTML:false,cellStyles:true,cellDates:false,sheetStubs:true});
 if(!book.SheetNames.length||book.SheetNames.length>128)throw Error('XLSX must contain 1–128 worksheets.');
 return book;
}
function xlsxSheets(book){return book.SheetNames.map((name,i)=>({name,hidden:Boolean(book.Workbook?.Sheets?.[i]?.Hidden)}))}
function blankCell(cell){return !cell||cell.t==='z'||cell.v===undefined||cell.v===null||cell.v===''}
function xlsxCellValue(cell,kind,line,book){
 if(cell?.f!==undefined||cell?.F!==undefined)throw Error('Formula in mapped field on worksheet row '+line+'. Export values only.');
 if(blankCell(cell))return '';
 if(cell.t==='s'||cell.t==='str')return String(cell.v);
 if(cell.t!=='n'||!Number.isFinite(cell.v))throw Error('Unsupported cell type on worksheet row '+line+'.');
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
 if(range.s.c<0||range.e.c>=128||range.e.r-headerRow+1>MAX_ROWS||range.e.r>=1_048_576||headerRow-1<range.s.r||headerRow-1>=range.e.r)throw Error('Selected worksheet is empty or exceeds row/column limits.');
 const width=range.e.c-range.s.c+1,count=range.e.r-headerRow+1;
 if(width<3||width*(count+1)>XLSX_LIMITS.cells)throw Error('Selected worksheet exceeds the 1,000,000-cell limit.');
 if(sheet['!merges']?.length||sheet['!rows']?.some((r,i)=>i>=headerRow-1&&(r?.hidden||r?.hpt===0||r?.hpx===0))||sheet['!cols']?.some(c=>c?.hidden||c?.width===0))throw Error('Merged cells, hidden rows or hidden columns are unsupported. Export visible, unmerged values.');
 const get=(r,c)=>sheet[XLSX.utils.encode_cell({r,c:range.s.c+c})];
 const header=Array.from({length:width},(_,c)=>{const cell=get(headerRow-1,c);return cell?.t==='s'&&cell.f===undefined&&cell.F===undefined?String(cell.v):''});
 if(header.some(x=>!x.trim())||new Set(header).size!==header.length)throw Error('Worksheet headers must be non-empty unique text values.');
 return {header,count,get,first:headerRow,last:range.e.r};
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
 if(range.e.c>=128)return {sheets,sheet:name,reason:'Worksheet exceeds the column limit.'};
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
function mappedXlsxRows(book,layout,mapping,role){
 const t=xlsxTable(book,layout),names=['id','date','amount',...(mapping.scope?['scope']:[])],cols=names.map(k=>t.header.indexOf(mapping[k]));
 if(cols.some(i=>i<0)||new Set(cols).size!==cols.length)throw Error(role+': confirm three distinct required columns and a separate optional scope.');
 const records=[];
 for(let r=t.first;r<=t.last;r++){
  const line=r+1,values=cols.map((c,i)=>xlsxCellValue(t.get(r,c),names[i],line,book));
  records.push({line,fields:values});
 }
 return mapRecords(names.map(k=>mapping[k]),records,mapping,role);
}
