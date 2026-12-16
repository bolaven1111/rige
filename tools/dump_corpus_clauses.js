/* 从七套语料抽取分句，并用当前规则教师打 8 类弱标签，供小模型 M1 训练补充真实分布。
 * 运行：node tools/dump_corpus_clauses.js
 * 输出：tools/data/corpus_clauses.jsonl（含 suite 号，训练时可留出 suite5）
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");
var store={};
var ctx={
  console:console, Date:Date, Math:Math, JSON:JSON, parseInt:parseInt, parseFloat:parseFloat,
  isNaN:isNaN, Number:Number, String:String, Array:Array, Object:Object, RegExp:RegExp, Error:Error,
  localStorage:{getItem:function(k){return store[k]||null;},setItem:function(k,v){store[k]=String(v);},removeItem:function(k){delete store[k];}}
};
vm.createContext(ctx);
vm.runInContext(parserSrc+";this.__api={isTaskishLegacy:isTaskishLegacy,analyzeOpenClause:analyzeOpenClause,openExcludeReason:openExcludeReason,isSymptomClause:isSymptomClause,parseDate:parseDate,parseTime:parseTime,parsePlace:parsePlace};",ctx);
var A=ctx.__api;
var DEFAULT_BASE=new Date(2026,10,24);
function dateOf(s){ var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s||""); return m?new Date(+m[1],+m[2]-1,+m[3]):DEFAULT_BASE; }
function mapReason(r){
  if(!r) return "info";
  if(/否定|无需/.test(r)) return "negation";
  if(r==="过去") return "past";
  if(r==="疑问") return "question";
  if(r==="商量") return "discuss";
  if(r==="假设") return "hypothesis";
  if(r==="闲聊") return "chat";
  return "info";
}
var out=[]; var seen={};

function overlap(a,b){ return a[0]<b[1] && b[0]<a[1]; }
function pseudoSpans(cl, base, lab){
  var spans=[], covered=[];
  function add(tag,s,e){
    s=Math.max(0,s); e=Math.min(cl.length,e);
    if(s>=e) return;
    var sp=[s,e];
    for(var i=0;i<covered.length;i++){ if(overlap(sp,covered[i])) return; }
    covered.push(sp); spans.push([tag,s,e]);
  }
  var dd=A.parseDate(cl,base);
  if(dd && dd.text){ var di=cl.indexOf(dd.text); if(di>=0) add("DATE",di,di+dd.text.length); }
  var dm=cl.match(/(?:上午|早上|早晨|凌晨|下午|午后|中午|晚上|傍晚|夜里|夜间|今晚|明晚|晚)?\s*(?:\d{1,2}[:：]\d{2}|\d{1,2}\s*点(?:\s*半|[一二三四五六七八九十]{1,3}\s*分?)?|[一二两三四五六七八九十]{1,2}\s*点(?:\s*半|[一二三四五六七八九十]{1,3}\s*分?)?)\s*(?:前|之前|以前)?/);
  if(dm && A.parseTime(dm[0])) add("TIME",dm.index,dm.index+dm[0].length);
  var pl=A.parsePlace(cl);
  if(pl){ var pi=cl.indexOf(pl); if(pi>=0) add("PLACE",pi,pi+pl.length); }
  if(lab==="task"){
    // 任务核心：去掉时间/地点后的剩余段，再去掉句首礼貌/提醒前缀与句尾语气词
    var segs=[], i=0;
    var cov=covered.slice().sort(function(a,b){return a[0]-b[0];});
    while(i<cl.length){
      var hit=null;
      for(var j=0;j<cov.length;j++){ if(i>=cov[j][0]&&i<cov[j][1]){ hit=cov[j]; break; } }
      if(hit){ i=hit[1]; continue; }
      var s0=i; while(i<cl.length){ var h2=false; for(var k=0;k<cov.length;k++){ if(i>=cov[k][0]&&i<cov[k][1]){ h2=true; break; } } if(h2) break; i++; }
      if(i>s0) segs.push([s0,i]);
    }
    var PRE=/^(?:老婆说|老公说|王老师说|张主任说|我妈说|班主任说|家长群里说|同事说|记得|别忘了|别忘记|千万别忘|麻烦|请你|请|帮我|帮忙|顺手|顺便|务必|一定要|需要|应该|要|得|该|先|尽快|抓紧|你|您|我们|咱们|那个|对了)[，,]?/;
    var POST=/[啊吧哈呀哦呢啦，,。；;]+$/;
    segs.forEach(function(sg){
      var txt=cl.slice(sg[0],sg[1]), s=sg[0], e=sg[1], m;
      while((m=PRE.exec(txt)) && m[0].length && s+m[0].length<e){ s+=m[0].length; txt=cl.slice(s,e); }
      var mp=POST.exec(txt); if(mp && mp[0].length<e-s){ e-=mp[0].length; }
      if(e-s>=1) add("CORE",s,e);
    });
  }
  spans.sort(function(a,b){return a[1]-b[1];});
  return spans;
}
function toBIO(text, spans){
  var tags=[]; for(var i=0;i<text.length;i++) tags.push("O");
  spans.forEach(function(sp){
    var tag=sp[0], s=sp[1], e=sp[2];
    if(s>=e||s<0||e>text.length) return;
    tags[s]="B-"+tag;
    for(var i=s+1;i<e;i++) tags[i]="I-"+tag;
  });
  return tags;
}

[1,2,3,4,5,6].forEach(function(n){
  var cases=JSON.parse(fs.readFileSync(path.join(ROOT,"tests/corpus7/suite"+n+".json"),"utf8"));
  cases.forEach(function(c){
    var base=c.base?dateOf(c.base):DEFAULT_BASE;
    var text=String(c.text||"").replace(/\n+/g,"。");
    var clauses=text.split(/[，,。；;！？!?、\n]+/).map(function(x){return x.trim();}).filter(Boolean);
    clauses.forEach(function(cl){
      if(cl.length<2||cl.length>45) return;
      var key=n+"|"+cl; if(seen[key]) return; seen[key]=1;
      var lab="info", src="none";
      if(A.isTaskishLegacy(cl,base)){ lab="task"; src="legacy"; }
      else{
        var oa=A.analyzeOpenClause(cl,base);
        if(oa && oa.hit){ lab="task"; src="open"; }
        else if(A.isSymptomClause(cl)) lab="info";
        else lab=mapReason(A.openExcludeReason(cl,base));
      }
      /* 通知/接龙/制度/祝贺/身份碎片：即使开放规则误命中，也不作为模型的任务正例 */
      if(lab==="task" && src==="open" && /(接龙|邮箱|@|报送至|扫码|回执|称号|祝贺|恭喜|鼓掌|根据.{0,8}(规定|常规|制度)|按照.{0,8}(规定|常规|安排)|后勤处|教导处|教务处|我是.{0,6}(老师|主任|小李)|转发.{0,8}(通知|安排|消息)|食堂|菜谱|午餐)/.test(cl)){
        lab="info"; src="notice";
      }
      var sp=pseudoSpans(cl,base,lab);
      out.push({text:cl,label:lab,src:src,suite:n,id:c.id,base:c.base||null,spans:sp,tags:toBIO(cl,sp)});
    });
  });
});
var f=path.join(__dirname,"data","corpus_clauses.jsonl");
fs.writeFileSync(f,out.map(function(x){return JSON.stringify(x);}).join("\n")+"\n");
var cnt={}; out.forEach(function(x){cnt[x.label]=(cnt[x.label]||0)+1;});
console.log("clauses",out.length,cnt);
