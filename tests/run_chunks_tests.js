/* 日格 V4.1.2 大爆炸词块切分专项测试（无依赖）
 * 运行：node tests/run_chunks_tests.js
 * 底线：任何输入下，词块按顺序拼回去必须与原文逐字一致（不丢字、不改字）。
 * 目标：在保留全部字符的前提下，按词切分、不出现旧式 4 字硬切碎片。
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var a=html.indexOf("var SEG_WORDS=");
var b=html.indexOf("// 农历数据 1900-2100",a);
if(a<0||b<0) throw new Error("index.html 缺少 SEG_WORDS 或 segment 块");
var segSrc=html.slice(a,b);

var ctx={console:console, Array:Array, Math:Math, RegExp:RegExp, String:String, JSON:JSON};
vm.createContext(ctx);
vm.runInContext(segSrc+";this.segment=segment;this.segInit=segInit;",ctx);
var segment=ctx.segment;

var passed=0, failed=0, failures=[];
function ok(cond,name,extra){
  if(cond) passed++;
  else{ failed++; failures.push(name+(extra?" :: "+extra:"")); }
}
function eqChunks(text, expected, name){
  var got=segment(text);
  ok(JSON.stringify(got)===JSON.stringify(expected), name, JSON.stringify(got)+" != "+JSON.stringify(expected));
  ok(got.join("")===text, name+" · 逐字还原", JSON.stringify(got.join("")));
}

/* 1. 全字保留 + 词级切分 */
eqChunks("明天下午三点在教室开家长会",["明天","下午","三点","在","教室","开","家长会"],"日期时间按词切块，虚词「在」保留");
eqChunks("提醒各位班主任周五前交班级榜样学生材料",["提醒","各位","班主任","周五","前","交","班级","榜样","学生","材料"],"各位/周五/前均保留，榜样/材料不拆");
eqChunks("下周三前把体检表交到德育处",["下周三","前","把","体检表","交","到","德育处"],"体检表完整，把/到保留");
eqChunks("12月29号下午2点在二楼会议室组织大扫除",["12月","29号","下午","2点","在","二楼","会议室","组织","大扫除"],"日期时间拆成小词块，不丢字");
eqChunks("记得带红领巾和回执单",["记得","带","红领巾","和","回执单"],"记得/和保留为可选词块");
eqChunks("把快递取回来顺便买菜",["把","快递","取","回来","顺便","买菜"],"回来/顺便保留，买菜成词");
eqChunks("月底前把体检报告发给王主任",["月底","前","把","体检","报告","发","给","王主任"],"称谓合并王主任，给保留");
eqChunks("布置中队角",["布置","中队角"],"后缀合并：中队角");
eqChunks("12:30-15:30三楼会议室，带身份证！",["12:30","-","15:30","三楼","会议室","，","带","身份证","！"],"时段/标点原样保留");

/* 2. mini 跨度：只改变切口，不删字符 */
(function(){
  var orig=ctx.ArgusModel;
  ctx.ArgusModel={
    isReady:function(){ return true; },
    predictM2:function(t){
      return {spans:{DATE:t.indexOf("明天")>=0?["明天"]:[],TIME:[],PLACE:t.indexOf("幸福里")>=0?["幸福里"]:[],CORE:[]}};
    }
  };
  eqChunks("明天去幸福里取快递",["明天","去","幸福里","取","快递"],"mini 标出的 PLACE 整块成词、DATE 仍保留");
  ctx.ArgusModel=orig;
})();

/* 3. 教师 1000 条：逐字还原 100% + 切分质量门槛 */
var rows=fs.readFileSync(path.join(ROOT,"tools/data/teacher_1000.jsonl"),"utf8").trim().split("\n").map(JSON.parse);
var mismatch=0;
rows.forEach(function(r){
  ["text","title"].forEach(function(f){
    var t=r[f]||"";
    if(segment(t).join("")!==t) mismatch++;
  });
});
ok(mismatch===0,"教师 1000 条（正文+标题共 2000 段）逐字还原 100%","mismatch="+mismatch);

function stats(field){
  var chunks=0, chars=0, single=0, gt4=0, bad=0;
  var PUNCT=/^[\s，,。；;：:、！？!?（）()【】《》""''·…—\-_\/\\|]+$/;
  rows.forEach(function(r){
    var cs=segment(r[field]||"");
    cs.forEach(function(c){
      if(PUNCT.test(c)) return;
      chunks++; chars+=c.length;
      if(c.length===1) single++;
      if(c.length>4) gt4++;
      if(/^(员教学视|接黑板|辅导学困|因病缺|里转出学|管午休|别又忘|费明细|主持晨|视力筛)$/.test(c)) bad++;
    });
  });
  return {chunks:chunks, avg:chars/chunks, single:single/chunks, gt4:gt4, bad:bad};
}
var st=stats("title"), sx=stats("text");
ok(st.avg>=2.0,"标题平均词块长度 "+st.avg.toFixed(2)+" ≥ 2.0（基线 1.89）",JSON.stringify(st));
ok(st.single<=0.08,"标题单字词块占比 "+(st.single*100).toFixed(1)+"% ≤ 8%（基线 29.1%）",JSON.stringify(st));
ok(st.gt4===0,"标题不存在超过 4 字的词块",JSON.stringify(st));
ok(st.bad===0,"标题无旧式硬切碎片",JSON.stringify(st));
ok(sx.bad===0,"正文无旧式硬切碎片",JSON.stringify(sx));
ok(sx.gt4===0,"正文不存在超过 4 字的词块",JSON.stringify(sx));

/* 4. 静态检查 */
ok(html.indexOf("function segment(text){")>=0 && html.indexOf("var SEG_WORDS=")>=0,"index.html 含词典切分实现");
ok(html.indexOf("finalOut.join(\"\")!==src")>=0,"segment 内置逐字还原兜底校验");
ok(html.indexOf("cs.slice(0,n)")<0,"已移除未知字按 4 字硬切兜底");
ok(html.indexOf("segModelSpans")>=0 && html.indexOf("predictM2(text)")>=0,"segment 接入 mini M2 跨度");

console.log("passed "+passed+", failed "+failed);
if(failed){ failures.forEach(function(f){ console.log("FAIL "+f); }); process.exit(1); }
