/* 在七套语料上做影子模式离线评估（只统计、不改变解析）：
 * node tools/eval_shadow.js  → tools/shadow_eval.json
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
vm.runInContext(parserSrc+";this.__api={ArgusModel:ArgusModel,parseAllDetail:parseAllDetail,argusShadowCompareClause:argusShadowCompareClause,argusShadowStats:argusShadowStats,argusShadowClear:argusShadowClear};",ctx);
var A=ctx.__api;
var MODEL=require(path.join(ROOT,"argus-model.js"));
if(!A.ArgusModel.load(MODEL)) throw new Error("模型加载失败");
A.argusShadowClear();
var DEFAULT_BASE=new Date(2026,10,24);
function dateOf(s){ var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s||""); return m?new Date(+m[1],+m[2]-1,+m[3]):DEFAULT_BASE; }
var diffs=[], total=0;
[1,2,3,4,5,6].forEach(function(n){
  var cases=JSON.parse(fs.readFileSync(path.join(ROOT,"tests/corpus7/suite"+n+".json"),"utf8"));
  cases.forEach(function(c){
    var base=c.base?dateOf(c.base):DEFAULT_BASE;
    A.parseAllDetail(c.text, base, {grades:"二年级,五年级",subject:"数学",classes:"二2班,五3班"});
    c.text.replace(/\n+/g,"。").split(/[，,。；;！？!?、\n]+/).map(function(x){return x.trim();}).filter(function(x){return x.length>=2&&x.length<=60;}).forEach(function(cl){
      total++;
      var it=A.argusShadowCompareClause(cl,base);
      if(it.diffTask||it.diffDate||it.diffTime||it.diffPlace||it.diffTitle){
        it.suite=n; it.id=c.id; diffs.push(it);
      }
    });
  });
});
var st=A.argusShadowStats();
var bySuite={};
diffs.forEach(function(d){ bySuite[d.suite]=(bySuite[d.suite]||0)+1; });
function pct(x){ return Math.round(x*1000)/10; }
var out={
  model:A.ArgusModel.info(),
  corpus:{cases:685,clauses:total,diffs:diffs.length,diffRate:pct(diffs.length/total)},
  stats:st,
  task:{agree:st.taskAgree,ruleOnly:st.taskRuleOnly,modelOnly:st.taskModelOnly,agreeRate:pct(st.taskAgree/Math.max(1,st.clauses))},
  slots:{dateDiff:st.dateDiff,timeDiff:st.timeDiff,placeDiff:st.placeDiff,titleDiff:st.titleDiff},
  diffsBySuite:bySuite,
  samples:{
    ruleOnlyTask:diffs.filter(function(d){return d.diffTask&&d.ruleTask;}).slice(0,12).map(function(d){return {t:d.text,rule:d.ruleTitle,modelLabel:d.modelLabel,modelP:d.modelP,modelCore:d.modelCore};}),
    modelOnlyTask:diffs.filter(function(d){return d.diffTask&&!d.ruleTask;}).slice(0,12).map(function(d){return {t:d.text,rule:"非任务",modelLabel:d.modelLabel,modelP:d.modelP,modelCore:d.modelCore};}),
    slotDiffs:diffs.filter(function(d){return d.diffDate||d.diffTime||d.diffPlace||d.diffTitle;}).slice(0,12).map(function(d){return {t:d.text,rule:[d.ruleTitle,d.ruleDate,d.ruleTime,d.rulePlace].join(" | "),model:[d.modelCore,d.modelDate,d.modelTime,d.modelPlace].join(" | "),tags:(d.diffDate?"D":"")+(d.diffTime?"T":"")+(d.diffPlace?"P":"")+(d.diffTitle?"H":"")};})
  }
};
fs.writeFileSync(path.join(__dirname,"shadow_eval.json"),JSON.stringify(out,null,1));
console.log(JSON.stringify({corpus:out.corpus,stats:st,diffsBySuite:bySuite},null,1));
