/* 在七套语料的 leftovers 上评估模型补位精度（只离线统计，不改解析）：
 * node tools/eval_assist.js  → tools/assist_eval.json
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");
var store={};
var ctx={console:console,Date:Date,Math:Math,JSON:JSON,parseInt:parseInt,parseFloat:parseFloat,isNaN:isNaN,Number:Number,String:String,Array:Array,Object:Object,RegExp:RegExp,Error:Error,Float32Array:Float32Array,Uint8Array:Uint8Array,Int8Array:Int8Array,
  localStorage:{getItem:function(k){return Object.prototype.hasOwnProperty.call(store,k)?store[k]:null;},setItem:function(k,v){store[k]=String(v);},removeItem:function(k){delete store[k];}}};
vm.createContext(ctx);
vm.runInContext(parserSrc+";this.__api={ArgusModel:ArgusModel,parseAllDetail:parseAllDetail,argusAssistSet:argusAssistSet,argusAssistFilter:argusAssistFilter};",ctx);
var A=ctx.__api;
var modelPath=process.argv[2]?path.resolve(process.argv[2]):path.join(ROOT,"argus-model.js");
var MODEL=require(modelPath);
if(!A.ArgusModel.load(MODEL)) throw new Error("模型加载失败");
A.argusAssistSet(false);
var DEFAULT_BASE=new Date(2026,10,24);
function dateOf(s){ var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s||""); return m?new Date(+m[1],+m[2]-1,+m[3]):DEFAULT_BASE; }
var seen={}, all=[];
[1,2,3,4,5,6].forEach(function(n){
  var cases=JSON.parse(fs.readFileSync(path.join(ROOT,"tests/corpus7/suite"+n+".json"),"utf8"));
  cases.forEach(function(c){
    var base=c.base?dateOf(c.base):DEFAULT_BASE;
    var res=A.parseAllDetail(c.text, base, {grades:"二年级,五年级",subject:"数学",classes:"二2班,五3班"});
    (res.leftovers||[]).forEach(function(x){ if(!seen[x]){ seen[x]=1; all.push({text:x,suite:n,id:c.id,base:c.base||null}); } });
  });
});
var rows=all.map(function(x){
  var m1=A.ArgusModel.predictM1(x.text), m2=A.ArgusModel.predictM2(x.text);
  var f=A.argusAssistFilter(x.text, m1, m2);
  return {text:x.text,suite:x.suite,id:x.id,label:m1.label,p:Math.round(m1.pTask*100)/100,
          core:(m2.spans.CORE||[]).join(""),passed:!!f,title:f?f.title:""};
});
var th={};
[0.7,0.8,0.85,0.9,0.95].forEach(function(t){ th[String(t)]=rows.filter(function(r){return r.label==="task"&&r.p>=t;}).length; });
var out={
  model:A.ArgusModel.info(),
  totals:{leftovers:rows.length,modelTask:rows.filter(function(r){return r.label==="task";}).length,byThreshold:th,
          passedFilter:rows.filter(function(r){return r.passed;}).length},
  passed:rows.filter(function(r){return r.passed;}),
  modelTaskHighNotPassed:rows.filter(function(r){return r.label==="task"&&r.p>=0.85&&!r.passed;}),
  examples:rows.filter(function(r){return r.label==="task"&&r.p>=0.85;}).slice(0,40)
};
fs.writeFileSync(path.join(__dirname,"assist_eval.json"),JSON.stringify(out,null,1));
console.log(JSON.stringify({model:out.model.v,params:out.model.params,totals:out.totals},null,1));
console.log("PASSED:",out.passed.map(function(r){return r.p+" "+r.text+" => "+r.title;}).join(" | "));
