/* 七套历史语料回归（run_corpus7）
 * 运行：node tests/run_corpus7.js [--verbose] [--suite=1,2,...]
 * 语料来自《日格PWA-七套测试语料合集》解析语料部分（原 685 条；已按要求移除困难样例 CH012，现 684 条）。
 * 口径按合集说明复刻：默认基准日 2026-11-24，逐条 base 覆盖，
 * 统一设置 {grades:"二年级,五年级", subject:"数学", classes:"二2班,五3班"}。
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(process.env.RIGE_HTML||path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
if(blocks.length<2) throw new Error("index.html 缺少两个 <script> 块");
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");

var store={};
var ctx={
  console:console, Date:Date, Math:Math, JSON:JSON,
  parseInt:parseInt, parseFloat:parseFloat, isNaN:isNaN, Number:Number,
  String:String, Array:Array, Object:Object, RegExp:RegExp, Error:Error,
  localStorage:{
    getItem:function(k){ return Object.prototype.hasOwnProperty.call(store,k)?store[k]:null; },
    setItem:function(k,v){ store[k]=String(v); },
    removeItem:function(k){ delete store[k]; }
  }
};
vm.createContext(ctx);
vm.runInContext(parserSrc+";this.__api={parseAll:parseAll};",ctx);
var PARSER=ctx.__api;

var SETTINGS={grades:"二年级,五年级",subject:"数学",classes:"二2班,五3班"};
var DEFAULT_BASE=new Date(2026,10,24); // 2026-11-24 周二
function dateOf(s){
  var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s||"");
  if(!m) return DEFAULT_BASE;
  return new Date(Number(m[1]),Number(m[2])-1,Number(m[3]));
}
var verbose=process.argv.indexOf("--verbose")>=0;
var only=null;
process.argv.forEach(function(a){
  if(a.indexOf("--suite=")===0) only=a.slice(8).split(",").map(Number);
});
function norm(v){ return (v===null||v===undefined)?"":String(v); }
function hasTitleAny(t,E){
  if(!E.title_any) return true;
  var hay=(t.title||"")+" "+(t.note||"");
  return E.title_any.some(function(w){ return hay.indexOf(w)>=0; });
}
function hasNoteAny(t,E){
  if(!E.note_any) return true;
  var hay=(t.title||"")+" "+(t.note||"");
  return E.note_any.some(function(w){ return hay.indexOf(w)>=0; });
}
var BAD_TITLE_TIME=/(\d{1,2}[:：]\d{2}|\d{1,2}[点时]|[今明后昨]天|[上下本这那]{1,2}(?:周|星期|礼拜)[一二三四五六日天末]?|(?:周|星期|礼拜)[一二三四五六日天末]|[一二三四五六七八九十\d]{1,2}月[一二三四五六七八九十\d]{1,2}[日号]|上午|下午|晚上|早上|中午|傍晚|凌晨)/;
function cmpTask(t,E,suite){
  var errs=[];
  function chk(name,exp,act){
    var e=norm(exp), a=norm(act);
    if(e!==a) errs.push(name+" 期望["+e+"] 实际["+a+"]");
  }
  if(Object.prototype.hasOwnProperty.call(E,"date")) chk("date",E.date,t.date);
  if(Object.prototype.hasOwnProperty.call(E,"time")) chk("time",E.time,t.time);
  if(Object.prototype.hasOwnProperty.call(E,"end_time")) chk("endTime",E.end_time,t.endTime);
  if(Object.prototype.hasOwnProperty.call(E,"anchor")) chk("anchor",E.anchor,t.anchor);
  if(Object.prototype.hasOwnProperty.call(E,"place")) chk("place",E.place,t.place);
  if(Object.prototype.hasOwnProperty.call(E,"cat")) chk("cat",E.cat,t.category);
  if(E.titlePrefix && String(t.title||"").indexOf(E.titlePrefix)!==0) errs.push("titlePrefix 期望["+E.titlePrefix+"] 实际["+t.title+"]");
  if(E.title_any && !hasTitleAny(t,E)) errs.push("title_any "+JSON.stringify(E.title_any)+" 实际["+t.title+"/"+t.note+"]");
  if(E.note_any && !hasNoteAny(t,E)) errs.push("note_any "+JSON.stringify(E.note_any)+" 实际["+t.title+"/"+t.note+"]");
  if((suite===1||suite===2) && BAD_TITLE_TIME.test(t.title||"")) errs.push("标题含日期/时间词 ["+t.title+"]");
  return errs;
}
function matchBest(tasks,expected,suite){
  var used=[], pairs=[];
  for(var i=0;i<expected.length;i++){
    var best=-1,bestErrs=null;
    for(var j=0;j<tasks.length;j++){
      if(used[j]) continue;
      var errs=cmpTask(tasks[j],expected[i],suite);
      if(!bestErrs || errs.length<bestErrs.length){ best=j; bestErrs=errs; }
      if(errs.length===0) break;
    }
    if(best>=0){ used[best]=true; pairs.push({exp:expected[i],task:tasks[best],errs:bestErrs}); }
    else pairs.push({exp:expected[i],task:null,errs:["缺少对应任务"]});
  }
  return pairs;
}
var suites=[
  {n:1,file:"suite1.json",name:"学校通知语料"},
  {n:2,file:"suite2.json",name:"多任务语料"},
  {n:3,file:"suite3.json",name:"Argus1.5柔性请求"},
  {n:4,file:"suite4.json",name:"生活口语语料"},
  {n:5,file:"suite5.json",name:"冻结挑战集"},
  {n:6,file:"suite6.json",name:"多任务专项回归"}
];
var totalPass=0,totalFail=0,firstFails=[];
suites.forEach(function(S){
  if(only && only.indexOf(S.n)<0) return;
  var cases=JSON.parse(fs.readFileSync(path.join(__dirname,"corpus7",S.file),"utf8"));
  var pass=0,fail=0,detail=[];
  cases.forEach(function(c){
    var base=c.base?dateOf(c.base):DEFAULT_BASE;
    var tasks;
    try{ tasks=PARSER.parseAll(c.text, base, SETTINGS); }
    catch(e){ fail++; detail.push(c.text+" :: 解析异常 "+e.message); return; }
    var exp=c.expected||[];
    var casErrs=[];
    if(exp.length===0){
      if(tasks.length!==0) casErrs.push("负例期望 0 张，实际 "+tasks.length+" 张："+tasks.map(function(t){return t.title;}).join("/"));
    }else{
      var pairs=matchBest(tasks,exp,S.n);
      pairs.forEach(function(pr){
        pr.errs.forEach(function(e){ casErrs.push(e); });
      });
      var extra=tasks.filter(function(t,i){ return !pairs.some(function(pr){return pr.task===t;}); });
      if(extra.length) casErrs.push("多出 "+extra.length+" 张："+extra.map(function(t){return t.title;}).join("/"));
      if(tasks.length!==exp.length) casErrs.push("任务数期望 "+exp.length+" 实际 "+tasks.length);
    }
    if(casErrs.length===0) pass++;
    else{
      fail++;
      detail.push("["+c.id+"] "+c.text.replace(/\n/g,"\\n")+"\n    -> "+casErrs.join("；")+"\n    实际："+JSON.stringify(tasks.map(function(t){return {title:t.title,date:t.date,time:t.time,endTime:t.endTime,anchor:t.anchor,place:t.place,cat:t.category,note:t.note,tier:t._argus&&t._argus.tier,tags:t.tags};})));
    }
  });
  console.log("第"+S.n+"套 "+S.name+"："+pass+" / "+cases.length+" 通过"+(fail?", "+fail+" 失败":""));
  if(detail.length){
    if(verbose) detail.forEach(function(d){ console.log("  FAIL "+d); });
    else detail.slice(0,10).forEach(function(d){ console.log("  FAIL "+d); });
    if(!verbose && detail.length>10) console.log("  ... 另有 "+(detail.length-10)+" 条（加 --verbose 查看全部）");
  }
  totalPass+=pass; totalFail+=fail;
});
console.log("========================================");
console.log("七套语料合计："+totalPass+" 通过 / "+totalFail+" 失败（共 "+(totalPass+totalFail)+" 条）");
process.exit(totalFail?1:0);
