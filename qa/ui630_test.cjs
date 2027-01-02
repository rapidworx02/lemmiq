/* Offline contract tests: fake API/DOM for key V6.3.0 changes; no network or money. */
const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm'), path=require('node:path');
const base=path.resolve(__dirname,'../backend/web');
const read=n=>fs.readFileSync(path.join(base,n),'utf8');
async function main(){
 const index=read('index.html'), sw=read('sw.js');
 assert.equal((index.match(/<button data-view=/g)||[]).length,6);
 assert.match(index,/<button data-view="q-creators" hidden/);
 assert.match(index,/v630_unified.css\?v=6.3.0/);
 assert.match(sw,/lemmiq-6[345]\d-r\d+/);
 assert.match(sw,/v630_unified.js\?v=6.3.0/);
 assert.ok(!read('v315_smart_ui.js').includes('id="v315QInput"'));
 assert.match(index,/id="agentQuestion"/);
 assert.match(index,/id="v630InsightsAsk"/);
 for(const key of ['All','Missed','Voice','Video'])assert.ok(index.includes('id="calls317'+key+'"'));
 console.log('PASS: primary nav, cache, shared Q input, four call filters');
 // Exercise directory render using known backend response fields and safe escaping.
 let dom={hidden:false,_html:'',nodes:[],get innerHTML(){return this._html},set innerHTML(v){this._html=v;this.nodes=Array.from(v.matchAll(/data-v630-business="([^"]+)"/g),m=>({dataset:{v630Business:m[1]}}))},
 querySelectorAll(sel){return sel==='[data-v630-business]'?this.nodes:[]}};
 const sample={enabled:true,items:[
  {id:1,name:'<Example>',category:'Retail',country:'AU',description:'Approved',owner_id:20,following:true,report:'Progress'},
  {id:2,name:'Another company',category:'Services',country:'AU',description:'Approved',owner_id:21,following:false}
 ],mine:[{id:3,name:'Pending Ltd',status:'PENDING',requirements:'Review'}]};
 let requests=[];
 const sandbox={window:{api:async (url,opts)=>{requests.push({url,opts});return sample}},document:{readyState:'loading',addEventListener(){},getElementById:id=>id==='v610Business'?dom:null}};
 vm.runInNewContext(read('connect610.js'),sandbox);
 await sandbox.window.v610Business();
 assert.match(dom.innerHTML,/&lt;Example&gt;/);assert.match(dom.innerHTML,/Another company/);assert.doesNotMatch(dom.innerHTML,/Pending Ltd|id="v610Apply"/);
 dom.nodes.find(n=>n.dataset.v630Business==='mine').onclick();await new Promise(r=>setImmediate(r));
 assert.match(dom.innerHTML,/&lt;Example&gt;/);assert.doesNotMatch(dom.innerHTML,/Another company|Pending Ltd/);
 dom.nodes.find(n=>n.dataset.v630Business==='applications').onclick();await new Promise(r=>setImmediate(r));
 assert.match(dom.innerHTML,/Pending Ltd/);assert.match(dom.innerHTML,/id="v610Apply"/);assert.doesNotMatch(dom.innerHTML,/Another company/);
 assert.ok(requests.every(x=>x.url==='/v610/partners'&&!x.opts?.body));
 sample.enabled=false;await sandbox.window.v610Business();assert.doesNotMatch(dom.innerHTML,/id="v610Apply"/);assert.match(dom.innerHTML,/Marketplace is not open/);
 console.log('PASS: directory discover/followed/applications, escaping, disabled marketplace, GET-only tab changes');
 // Evaluate exact budget helpers against admin configuration; no meeting start or ledger calls.
 const meet=read('meet/meet.js');
 const preview=meet.slice(meet.indexOf('function previewCreate630()'),meet.indexOf("$('create')?.addEventListener('input',previewCreate630)"));
 const estimate=meet.slice(meet.indexOf('function estimate()'),meet.indexOf('async function memberAction'));
 const out={}, f={elements:{max_people:{value:'5'},max_minutes:{value:'30'},scheduled:{value:'',required:false}}}, start={elements:{budget:{value:'150'}}}, button={};
 const context={config:{activation_q:10,minute_q:1,max_people:12,max_minutes:30},$:id=>({create:f,createBtn:button,start}[id]),text:(id,value)=>{out[id]=value}};
 vm.createContext(context);vm.runInContext(preview+estimate+'\npreviewCreate630();estimate();',context);
 assert.match(out.v630CreateEstimate,/150 participant-minutes/);assert.match(out.v630CreateEstimate,/160 Q/);assert.match(out.estimate,/140.0 participant-minutes/);
 start.elements.budget.value='10';vm.runInContext('estimate()',context);assert.match(out.estimate,/must exceed/);
 context.config.minute_q=0;start.elements.budget.value='150';vm.runInContext('estimate()',context);assert.match(out.estimate,/No per-minute charge/);
 f.elements.scheduled.required=true;vm.runInContext('previewCreate630()',context);assert.match(button.textContent,/scheduled/);
 console.log('PASS: 150 participant-minutes = 160 Q, 150 Q hold = 140 participant-minutes; activation floor, zero-rate, scheduled mode');
}
main().catch(e=>{console.error(e);process.exitCode=1});
