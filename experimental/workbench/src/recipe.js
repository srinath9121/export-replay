'use strict';
// A recipe contains only schema metadata, never filenames, transaction rows, or confirmation state.
const RECIPE_LIMIT=65536;
const AMOUNT_BASES=Object.freeze({gross:'Gross total (including tax)',net:'Net total (excluding tax)',untaxed:'Total (no tax applies)'});
const RECIPE_ROLES=['original','report'];
const RECIPE_FIELDS=['id','scope','date','amount','basis'];
function requireComparableBasis(original,report){
 if(typeof original!=='string'||original!==report||!Object.hasOwn(AMOUNT_BASES,original))throw Error('Choose the same amount basis for both files. Do not compare gross with net or unknown amounts.');
}
function exactKeys(value,keys){return value!==null&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));}
class HeaderChange extends Error {}
function validateRecipe(recipe,headers){
 if(!exactKeys(recipe,['version','format','currency',...RECIPE_ROLES])||recipe.version!==1||recipe.format!=='csv'||recipe.currency!=='INR')throw Error('Unsupported recipe format or version.');
 const mappings={};
 for(const role of RECIPE_ROLES){
  const entry=recipe[role];
  if(!exactKeys(entry,['headers','mapping'])||!Array.isArray(entry.headers)||!exactKeys(entry.mapping,RECIPE_FIELDS))throw Error('Invalid recipe structure.');
  if(entry.headers.length!==headers[role].length||entry.headers.some((h,i)=>typeof h!=='string'||h!==headers[role][i]))throw new HeaderChange((role==='original'?'Original':'Report')+' headers changed. Confirm columns manually and create a new recipe.');
  const m=entry.mapping,columns=[m.id,m.date,m.amount,...(m.scope?[m.scope]:[])];
  if(RECIPE_FIELDS.some(f=>typeof m[f]!=='string')||columns.some(h=>!h||!entry.headers.includes(h))||new Set(columns).size!==columns.length)throw Error('Recipe has missing or overlapping columns.');
  mappings[role]=Object.fromEntries(RECIPE_FIELDS.map(f=>[f,m[f]]));
 }
 if(Boolean(mappings.original.scope)!==Boolean(mappings.report.scope))throw Error('Choose scope in both files or neither.');
 requireComparableBasis(mappings.original.basis,mappings.report.basis);
 return mappings;
}
function createRecipe(headers,mappings){
 const recipe={version:1,format:'csv',currency:'INR'};
 for(const role of RECIPE_ROLES)recipe[role]={headers:[...headers[role]],mapping:Object.fromEntries(RECIPE_FIELDS.map(f=>[f,mappings[role][f]]))};
 validateRecipe(recipe,headers);
 return recipe;
}
