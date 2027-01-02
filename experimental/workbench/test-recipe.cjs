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
