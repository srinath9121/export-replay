const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const api=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'src/recipe.js'),'utf8')+'\n({requireComparableBasis,createRecipe,validateRecipe})');
const headers={original:['id','date','total','supplier'],report:['reference','when','amount','vendor']};
const maps={original:{id:'id',date:'date',amount:'total',scope:'supplier',basis:'gross'},report:{id:'reference',date:'when',amount:'amount',scope:'vendor',basis:'gross'}};
const copy=x=>JSON.parse(JSON.stringify(x));
assert.throws(()=>api.requireComparableBasis('gross','net'),/same amount basis/i);
assert.throws(()=>api.requireComparableBasis('',''),/same amount basis/i);
assert.throws(()=>api.requireComparableBasis('unknown','unknown'),/same amount basis/i);
assert.doesNotThrow(()=>api.requireComparableBasis('gross','gross'));
const recipe=api.createRecipe(headers,maps);
assert.equal(recipe.version,1);
assert.deepEqual(copy(api.validateRecipe(copy(recipe),headers)),maps);
for(const h of [['id','date','total','supplier','extra'],['id','total','date','supplier'],['id','date','net','supplier']]){
 assert.throws(()=>api.validateRecipe(copy(recipe),{...headers,original:h}),/headers changed/i);
}
for(const mutate of [r=>r.version=2,r=>r.original.mapping.amount='missing',r=>r.original.mapping.amount='id',r=>r.original.mapping.basis='net',r=>r.report.mapping.scope='',r=>r.original.rows=[{private:'row'}],r=>r.confirmed=true]){
 const bad=copy(recipe);mutate(bad);assert.throws(()=>api.validateRecipe(bad,headers));
}
assert.equal(Object.keys(recipe).sort().join(','),'currency,format,original,report,version');
console.log('Recipe validation, semantic amount gate, and schema-change tests passed.');

for(const key of ['__proto__','constructor','prototype']){
 const bad=copy(recipe);
 Object.defineProperty(bad.report.mapping,key,{value:{polluted:true},enumerable:true});
 assert.throws(()=>api.validateRecipe(copy(bad),headers),/structure/);
}
for(const mutate of [r=>delete r.report.mapping.basis,r=>r.format='xlsx',r=>r.currency='USD',r=>r.report.mapping.scope='amount']){
 const bad=copy(recipe);mutate(bad);assert.throws(()=>api.validateRecipe(bad,headers));
}
assert.throws(()=>api.validateRecipe(recipe,{...headers,report:['reference','when','amount']}),/Report headers changed/);

// Exercise the actual worker message boundary before any data is read.
async function checkWorker(){
 let reply,reads=0;
 const self={postMessage:value=>reply=value};
 const source=['recipe','engine','engine-extension'].map(name=>fs.readFileSync(path.join(__dirname,'src',name+'.js'),'utf8')).join('\n');
 vm.runInNewContext(source,{self,initSqlJs:()=>Promise.resolve({}),sqliteWasmBytes:[]});
 const file={arrayBuffer(){reads++;throw Error('unexpected read')}};
 const array=['gross'];
 for(const [a,b] of [['gross','net'],[undefined,undefined],['unknown','unknown'],['constructor','constructor'],[array,array]]){
  reply=null;
  await self.onmessage({data:{type:'compare',source:file,report:file,sourceMap:{basis:a},reportMap:{basis:b}}});
  assert.equal(reply.ok,false);
  assert.match(reply.error,/same amount basis/);
  assert.equal(reads,0);
 }
 console.log('Worker rejected incompatible and malformed bases before reading CSVs.');
}
checkWorker().catch(error=>{console.error(error);process.exitCode=1});
