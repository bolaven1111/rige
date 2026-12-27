/* 日格 V4.1.1 大爆炸词块切分专项测试（无依赖）
 * 运行：node tests/run_chunks_tests.js
 * 原理：从 index.html 提取 SEG_* 与 segment()，在 Node vm 中运行；
 *      覆盖词典切分、虚词/时间剔除、后缀与称谓合并、mini 跨度兜底、教师语料全量指标。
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
function eq(a,b,name){
  ok(JSON.stringify(a)===JSON.stringify(b),name,JSON.stringify(a)+" != "+JSON.stringify(b));
}

/* 1. 规则切分：拼标题的词块应干净、可点、长度合规 */
eq(segment("明天下午三点在教室开家长会"),["教室","开","家长会"],"日期时间剔除，保留地点与动作词块");
eq(segment("提醒各位班主任周五前交班级榜样学生材料"),["提醒","班主任","交","班级","榜样","学生","材料"],"虚词/称谓/日期剔除，榜样/材料不拆");
eq(segment("下周三前把体检表交到德育处"),["体检表","交","德育处"],"体检表完整、到/把不再成块");
eq(segment("12月29号下午2点在二楼会议室组织大扫除"),["二楼","会议室","组织","大扫除"],"数字日期时间剔除，楼层与会议室分开");
eq(segment("提交微课参赛作品"),["提交","微课","参赛","作品"],"参赛作品拆为可拼词块");
eq(segment("组织班级跳绳比赛"),["组织","班级","跳绳","比赛"],"跳绳不再被拆");
eq(segment("提交网络研修作业"),["提交","网络","研修","作业"],"网络研修拆分为词");
eq(segment("把快递取回来顺便买菜"),["快递","取","买菜"],"方向补语与顺便不回，买菜保持词块");
eq(segment("月底前把体检报告发给王主任"),["体检","报告","发","王主任"],"称谓与前缀单字合并：王主任");
eq(segment("记得带红领巾和回执单"),["带","红领巾","回执单"],"记得/和剔除");
eq(segment("布置中队角"),["布置","中队角"],"后缀合并：中队角");

/* 2. mini 跨度兜底：模型已就绪时，PLACE 整块、DATE/TIME 丢弃 */
(function(){
  var orig=ctx.ArgusModel;
  ctx.ArgusModel={
    isReady:function(){ return true; },
    predictM2:function(t){
      return {spans:{DATE:t.indexOf("明天")>=0?["明天"]:[],TIME:[],PLACE:t.indexOf("幸福里")>=0?["幸福里"]:[],CORE:[]}};
    }
  };
  eq(segment("明天去幸福里取快递"),["幸福里","取","快递"],"mini 标出的 PLACE 整块保留、DATE 丢弃");
  ctx.ArgusModel=orig;
})();

/* 3. 全量教师语料指标门槛（相对 V4.1.0 基线：标题单字 29.1%、平均 1.89；正文单字 45.2%、平均 1.86） */
var rows=fs.readFileSync(path.join(ROOT,"tools/data/teacher_1000.jsonl"),"utf8").trim().split("\n").map(JSON.parse);
function stats(field){
  var chunks=0, chars=0, single=0, gt4=0, glue=0, bad=0;
  var GLUE=/^(的|了|着|过|在|把|将|和|与|及|或|到|去|来|对|给|为|从|由|按|据|并|且|而|但|又|也|都|就|才|还|很|太|更|最|已|请|让|使|叫|被|跟|同|向|往|于是|以|之|其|时|啊|吧|呢|呀|嘛|哦|啦|哈|嗯)$/;
  rows.forEach(function(r){
    var cs=segment(r[field]||"");
    cs.forEach(function(c){
      chunks++; chars+=c.length;
      if(c.length===1) single++;
      if(c.length>4) gt4++;
      if(GLUE.test(c)) glue++;
      if(/[\s，,。；;：:、！？!?（）()【】]/.test(c)) bad++;
      if(/^(员教学视|接黑板|辅导学困|因只缺|因病缺|里转出学|管午休|别又忘|费明细|主持晨|视力筛)$/.test(c)) bad++;
    });
  });
  return {chunks:chunks, avg:chars/chunks, single:single/chunks, gt4:gt4/chunks, glue:glue, bad:bad};
}
var st=stats("title"), sx=stats("text");
ok(st.avg>=2.0 && st.avg<=2.7,"标题平均词块长度 %.2f（目标 2–4 字）".replace("%.2f",st.avg.toFixed(2)),JSON.stringify(st));
ok(st.single<=0.06,"标题单字词块占比 "+(st.single*100).toFixed(1)+"% ≤ 6%（基线 29.1%）",JSON.stringify(st));
ok(st.gt4===0,"标题不存在超过 4 字的词块",JSON.stringify(st));
ok(st.glue===0 && st.bad===0,"标题无虚词块与旧式硬切碎片",JSON.stringify(st));
ok(sx.avg>=2.0,"正文平均词块长度 "+(sx.avg||sx.avg===0?sx.avg.toFixed(2):"")+" ≥ 2.0（基线 1.86）",JSON.stringify(sx));
ok(sx.single<=0.18,"正文单字词块占比 "+(sx.single*100).toFixed(1)+"% ≤ 18%（基线 45.2%）",JSON.stringify(sx));
ok(sx.gt4===0,"正文不存在超过 4 字的词块",JSON.stringify(sx));
ok(sx.glue===0,"正文无虚词块",JSON.stringify(sx));

/* 4. 静态检查：版本号与旧 4 字硬切兜底已移除 */
ok(html.indexOf("function segment(text){")>=0 && html.indexOf("var SEG_WORDS=")>=0,"index.html 含新词典切分实现");
ok(html.indexOf("var SEG_WORDS=")>=0 && html.indexOf("cs.slice(0,n)")<0,"已移除未知字按 4 字硬切兜底");
ok(html.indexOf("segModelSpans")>=0 && html.indexOf("predictM2(text)")>=0,"segment 接入 mini M2 跨度");

console.log("passed "+passed+", failed "+failed);
if(failed){ failures.forEach(function(f){ console.log("FAIL "+f); }); process.exit(1); }
