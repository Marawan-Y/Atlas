const vm=require('vm'), fs=require('fs'), assert=require('assert');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this._text='';this.value='';this.hidden=false;}
  set textContent(v){this._text=String(v);this.children=[];}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
  append(el){this.children.push(el);}
  removeAttribute(k){delete this[k];}
}
const elements=new Map();
const get=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id)};
const status={checked:50,verified:0,confidence:{conflict:1},verdicts:{error:31},failed_companies:31,attempts:50,unresolved_checked:45,checked_companies:45,failures:{timeout:3},active:'',records:[
  {name:'Example AG',domain:'example.test',lei:'L',detail:'ambiguous Frankfurt court',category:'',stage:'',batch:'P3',issue:'court review',classification:'ambiguous_court',recovery:'',verdict:'review',version:'4.2.3',attempts:1,review:{token:'review1',registry:'Amtsgericht Frankfurt am Main HRB 33',proof:'https://example.test/',basis:'legal name + registration',actions:['confirmed ambiguity','reject match','defer'],discrepancy_sources:['https://example.test/']}}
],batches:{P0:{companies:0,total:0,done:0},P1:{companies:0,total:0,done:0},P2:{companies:0,total:0,done:0},P3:{companies:280,total:2046,done:50,eta:0},Aliases:{companies:9,total:84,done:0},Redirects:{companies:1,total:1,done:0}},pilot_done:50,pilot:{total:50,done:50,held:1996,complete:true,verdicts:{error:31,conflict:9,unproven:10}},redirect_screen:{},issues:{},sample:1000,sources:{},yields:{},baseline:{v3:32,v4:60,v41_options:579,v41_single:148},note:'Ready',current:'',run_total:0,run_done:0,retrying:false};
const calls=[];
const env={document:{getElementById:get,createElement:t=>new Element(t)},fetch:async(url,options)=>{calls.push([url,options]);return {ok:true,json:async()=>status}},setInterval:()=>{},console};
vm.createContext(env);
vm.runInContext(fs.readFileSync(require('path').join(__dirname,'../web/console42.js'),'utf8'),env);
(async()=>{
 await vm.runInContext('refresh()',env);
 assert(get('cases').textContent.includes('Amtsgericht Frankfurt am Main HRB 33'));
 assert(get('cases').textContent.includes('confirmed ambiguity'));
 assert(!get('cases').textContent.includes('confirmed discrepancy'));
 assert(get('jobs').textContent.includes('1996 outside pilot'));
 assert(get('jobs').textContent.includes('0 verified, 31 failed'));
 assert(vm.runInContext('buttons.P3.btn.disabled && buttons.P3.btn.textContent==="Pilot complete"',env));
 assert(vm.runInContext('buttons.Aliases.btn.disabled',env));
 let btn=get('cases').children[0].children.find(v=>v.tag==='div'&&v.children.some(c=>c.tag==='button')).children.find(c=>c.textContent==='confirmed ambiguity');
 await btn.onclick();
 assert(calls.some(([u,o])=>u==='/review/confirmed-ambiguity/review1'&&o.method==='POST'));
 assert(!get('error').textContent);
 console.log('Simulated DOM: pilot completion, blocked aliases, court action, review URL passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
