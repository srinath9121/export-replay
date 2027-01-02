'use strict';
// A recipe contains only schema metadata, never filenames, transaction rows, or confirmation state.
const RECIPE_LIMIT=65536;
const AMOUNT_BASES=Object.freeze({gross:'Gross total (including tax)',net:'Net total (excluding tax)',untaxed:'Total (no tax applies)'});
const RECIPE_ROLES=['original','report'];
const RECIPE_FIELDS=['id','scope','date','amount','basis'];
// Exact aliases are suggestions only; confirmation is still mandatory.
const COLUMN_ALIASES={id:['order_id','invoice_id','record_id','payment_id','order number','invoice number','id','reference'],date:['order_date','invoice_date','date','transaction_date','payment_date'],amount:['order_total_inr','amount_inr','invoice_amount','total_inr','amount','total','order_total']};
function suggestedColumn(headers,field){
 const candidates=headers.filter(h=>(COLUMN_ALIASES[field]||[]).includes(h.trim().toLowerCase()));
 return candidates.length===1?candidates[0]:'';
}
function requireComparableBasis(original,report){
 if(typeof original!=='string'||original!==report||!Object.hasOwn(AMOUNT_BASES,original))throw Error('Choose the same amount basis for both files. Do not compare gross with net or unknown amounts.');
}
function exactKeys(value,keys){return value!==null&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));}
class HeaderChange extends Error {}
function validateRecipe(recipe,headers,layouts){
 const csvOnly=recipe?.version===1&&recipe.format==='csv';
 const mixed=recipe?.version===2&&recipe.format==='tabular';
 if(!exactKeys(recipe,['version','format','currency',...RECIPE_ROLES])||(!csvOnly&&!mixed)||recipe.currency!=='INR')throw Error('Unsupported recipe format or version.');
 const mappings={};
 for(const role of RECIPE_ROLES){
  const entry=recipe[role];
  if(!exactKeys(entry,mixed?['headers','mapping','layout']:['headers','mapping'])||!Array.isArray(entry.headers)||!exactKeys(entry.mapping,RECIPE_FIELDS))throw Error('Invalid recipe structure.');
  const selected=layouts?.[role]??{format:'csv'},saved=mixed?entry.layout:{format:'csv'};
  if(!exactKeys(saved,saved?.format==='xlsx'?['format','sheet','headerRow']:['format'])||!['csv','xlsx'].includes(saved.format)||saved.format!==selected.format||(saved.format==='xlsx'&&(typeof saved.sheet!=='string'||!Number.isInteger(saved.headerRow)||saved.sheet!==selected.sheet||saved.headerRow!==selected.headerRow)))throw new HeaderChange('File type, worksheet or header row changed. Confirm columns manually and create a new recipe.');
  if(entry.headers.length!==headers[role].length||entry.headers.some((h,i)=>typeof h!=='string'||h!==headers[role][i]))throw new HeaderChange((role==='original'?'Original':'Report')+' headers changed. Confirm columns manually and create a new recipe.');
  const m=entry.mapping,columns=[m.id,m.date,m.amount,...(m.scope?[m.scope]:[])];
  if(RECIPE_FIELDS.some(f=>typeof m[f]!=='string')||columns.some(h=>!h||!entry.headers.includes(h))||new Set(columns).size!==columns.length)throw Error('Recipe has missing or overlapping columns.');
  mappings[role]=Object.fromEntries(RECIPE_FIELDS.map(f=>[f,m[f]]));
 }
 if(Boolean(mappings.original.scope)!==Boolean(mappings.report.scope))throw Error('Choose scope in both files or neither.');
 requireComparableBasis(mappings.original.basis,mappings.report.basis);
 return mappings;
}
function createRecipe(headers,mappings,layouts){
 const mixed=RECIPE_ROLES.some(role=>layouts?.[role]?.format==='xlsx'),recipe={version:mixed?2:1,format:mixed?'tabular':'csv',currency:'INR'};
 for(const role of RECIPE_ROLES)recipe[role]={headers:[...headers[role]],mapping:Object.fromEntries(RECIPE_FIELDS.map(f=>[f,mappings[role][f]])),...(mixed?{layout:{...layouts[role]}}:{})};
 validateRecipe(recipe,headers,layouts);
 return recipe;
}
