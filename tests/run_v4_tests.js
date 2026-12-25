/* 日格 Argus 4.0.0（V4）测试：P0 不变量 / P1 时态矩阵与篇章裁决 / 文档级金标 / P2 模型否决
 * 运行：node tests/run_v4_tests.js
 * 说明：不依赖任何第三方库；从 index.html 提取解析器块在 vm 中运行。
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");
var MODEL=require(path.join(ROOT,"argus-model.js"));

var store={};
var ctx={
  console:console, Date:Date, Math:Math, JSON:JSON, parseInt:parseInt, parseFloat:parseFloat,
  isNaN:isNaN, Number:Number, String:String, Array:Array, Object:Object, RegExp:RegExp, Error:Error,
  Float32Array:Float32Array, Uint8Array:Uint8Array, Int8Array:Int8Array,
  localStorage:{getItem:function(k){ return Object.prototype.hasOwnProperty.call(store,k)?store[k]:null; },
    setItem:function(k,v){ store[k]=String(v); }, removeItem:function(k){ delete store[k]; }},
  __store:store
};
vm.createContext(ctx);
vm.runInContext(parserSrc+";this.__api={parseAll:parseAll,parseAllDetail:parseAllDetail,parseDate:parseDate,parseTime:parseTime,parseDuration:parseDuration,parseRecurrence:parseRecurrence,parseDateRange:parseDateRange,parseSectionNote:parseSectionNote,resolveTemporal:resolveTemporal,classifyDocType:classifyDocType,classifyClauseRole:classifyClauseRole,finalizeTitle:finalizeTitle,v4TitleOf:v4TitleOf,isPastDay:isPastDay,fmtYMD:fmtYMD,argusModelAssist:argusModelAssist,ArgusModel:ArgusModel,argusAssistSet:argusAssistSet,isNoticePolicyClause:isNoticePolicyClause};",ctx);
var API=ctx.__api;
API.ArgusModel.load(MODEL);

var passed=0, failed=0, failures=[];
function ok(cond,name,extra){ if(cond) passed++; else { failed++; failures.push(name+(extra?" :: "+extra:"")); } }
function fmt(d){ return d?API.fmtYMD(d):""; }
function tasks(text, base){ return API.parseAllDetail(text, base||new Date(2026,11,24,10,0,0), {}).tasks; }

/* ============ A. P0：基准时刻不变量（12 条探针 × 00:00 / 10:00 / 23:00） ============ */
var PROBES=[
 ["夕阳情通知","各位班主任，2026年度“夕阳情”奖学金开始申请发放了。具体要求如下：\n一、奖励对象：公办义务教育阶段学校中品学兼优或在某一方面有突出表现的家庭困难学生。\n二、奖励办法\n获奖学生每人按300元标准发放奖学金，并颁发荣誉证书。\n\n请班主任于24日-28日前，上报申请学生情况，学校将张榜公示，并利用学期结业式对获奖学生进行颁奖表彰。",1,"上报申请学生情况","2026-12-28"],
 ["多任务通知","各位班主任：本周工作安排如下：\n1. 请于12月28日前上报运动会报名表；\n2. 请于2027年1月1日前提交教研计划；\n3. 请于12月28日下午第三节课召开家长会，并提前准备发言材料。",3,["上报运动会报名表","提交教研计划","召开家长会"],["2026-12-28","2027-01-01","2026-12-28"]],
 ["会议纪要","张三负责周三前交方案；李四跟进预算并周五汇报；王五整理家长反馈。",3,["交方案","跟进预算并汇报","整理家长反馈"],["2026-12-30","2026-12-25",null]],
 ["本周内","本周内把材料交了",1,"交材料","2026-12-27"],
 ["月底前","月底前提交总结",1,"交总结","2026-12-31"],
 ["下周三之前","下周三之前把教案交到教务处",1,"交教案","2026-12-30"],
 ["每周一","每周一早上交教案",1,"交教案","2026-12-28"],
 ["时长","明天下午三点开会，开一个小时",1,"开会","2026-12-25"],
 ["会议室","周三下午两点在会议室开会",1,"开会","2026-12-30"],
 ["看牙","周日下午去医院看牙",1,"看牙","2026-12-27"],
 ["记得","明天早上八点记得吃降压药",1,"吃降压药","2026-12-25"],
 ["选课通知","各位家长：请于12月28日前完成课后服务选课，逾期不报，后果自负。学校1月5日公布名单。",1,"完成课后服务选课","2026-12-28"]
];
(function(){
  PROBES.forEach(function(pr){
    var snaps=[];
    [0,10,23].forEach(function(h){
      var r=API.parseAllDetail(pr[1], new Date(2026,11,24,h,0,0), {});
      var sig=r.tasks.map(function(t){ return [t.title,t.date||null,t.time||null,t.duration||null,t.repeat?t.repeat.freq:null,t.assignee||""].join("|"); });
      snaps.push(JSON.stringify(sig));
      ok(r.tasks.length===pr[2], "P0 ["+pr[0]+"] "+h+":00 条数="+pr[2], r.tasks.length+" "+JSON.stringify(r.tasks.map(function(t){return t.title;})));
    });
    ok(snaps[0]===snaps[1] && snaps[1]===snaps[2], "P0 ["+pr[0]+"] 00:00/10:00/23:00 结果一致", snaps.join(" || "));
  });
  /* 逐项断言 */
  var t=tasks(PROBES[0][1])[0];
  ok(t && t.date==="2026-12-28" && t.startDate==="2026-12-24", "P0 区间 24日-28日前：取结束端 12-28 并保留起始端 12-24", JSON.stringify([t&&t.date,t&&t.startDate]));
  ok(tasks(PROBES[0][1]).length===1 && API.parseAllDetail(PROBES[0][1],new Date(2026,11,24,10),{}).leftovers.length===0, "P0 夕阳情通知只 1 张卡且无 leftover");
  var mt=tasks(PROBES[1][1]);
  ok(mt.length===3 && mt[0].title==="上报运动会报名表" && mt[1].title==="提交教研计划" && mt[2].title==="召开家长会", "P0 多任务通知 3 条且标题保留动宾短语", JSON.stringify(mt.map(function(x){return x.title;})));
  ok(mt[2].time===null && mt[2].timeNote==="第三节课" && mt[2].date==="2026-12-28", "P0 第三节课只作 timeNote，不伪造 09:50", JSON.stringify([mt[2].time,mt[2].timeNote]));
  var mm=tasks(PROBES[2][1]);
  ok(mm.length===3 && mm[0].assignee==="张三" && mm[1].assignee==="李四" && mm[2].assignee==="王五", "P0 会议纪要责任人进入 assignee", JSON.stringify(mm.map(function(x){return x.assignee;})));
  ok(mm.every(function(x){ return !/张三|李四|王五/.test(x.title); }), "P0 会议纪要标题不带人名", JSON.stringify(mm.map(function(x){return x.title;})));
  ok(mm[2].date===null, "P0 不同责任人不跨句继承上一人日期", String(mm[2].date));
  var dur=tasks(PROBES[7][1])[0];
  ok(dur.duration===60 && dur.title==="开会", "P0 开一个小时=60 分钟属性，不生成第二张卡", JSON.stringify([dur.title,dur.duration]));
  var wk=tasks(PROBES[6][1])[0];
  ok(wk.repeat && wk.repeat.freq==="weekly" && wk.repeat.byDay[0]===1 && wk.time==="09:00", "P0 每周一早上交教案带 repeat 与 09:00", JSON.stringify([wk.repeat,wk.time]));
  /* 标题不得含日期数字残片/提示词 */
  PROBES.forEach(function(pr){
    tasks(pr[1]).forEach(function(tt){
      ok(!/\d{1,2}\s*月|\d{1,2}\s*[日号]|前$|^记得|^请/.test(tt.title), "P0 标题无日期残片/提示词 ["+tt.title+"]");
    });
  });
  /* 过期任务（昨天/上周）仍被过滤，不把回顾叙述当任务 */
  ok(tasks("昨天已经把材料交上去了。").length===0, "P0 过期叙述不成卡");
  /* 当天截止不丢失：00:00 与 23:59 都保留当天任务 */
  [0,12,23].forEach(function(h){
    var r=tasks("请于今天下午5点前上报材料", new Date(2026,11,24,h,30,0));
    ok(r.length===1 && r[0].date==="2026-12-24", "P0 当天截止 "+h+":30 仍保留", JSON.stringify(r.map(function(x){return [x.title,x.date];})));
  });
})();

/* ============ B. P1：时态矩阵（解析器逐项） ============ */
(function(){
  var B=new Date(2026,11,24,10,0,0); // 2026-12-24 周四
  var cases=[
    ["明天","2026-12-25"],["后天","2026-12-26"],["大后天","2026-12-27"],["下周三","2026-12-30"],["周四","2026-12-24"],
    ["周日","2026-12-27"],["本周内","2026-12-27"],["这周内","2026-12-27"],["下周内","2027-01-03"],["月底前","2026-12-31"],
    ["12月31日","2026-12-31"],["2027年1月5日","2027-01-05"],["1月5日","2027-01-05"],["下个月5号","2027-01-05"],
    ["下个月第一个周一","2027-01-04"],["这个月最后一个工作日","2026-12-31"],["元旦前","2026-12-31"],["下周一","2026-12-28"],
    ["24日-28日","2026-12-28"],["12月24日至28日","2026-12-28"],["24号到28号","2026-12-28"],["周六","2026-12-26"],
    ["下下周三","2027-01-06"],["月底最后一个周五","2026-12-25"],["12月最后一个周五","2026-12-25"],["01-05","2027-01-05"]
  ];
  var pass=0, miss=[];
  cases.forEach(function(c){
    var r=API.parseDate(c[0],B);
    var d=r&&r.range&&r.end?r.end:r&&r.date;
    var got=d?fmt(d):"";
    if(got===c[1]) pass++; else miss.push(c[0]+" → "+got+" (期望 "+c[1]+")");
  });
  ok(pass/cases.length>=0.95, "P1 时态矩阵·日期 "+pass+"/"+cases.length, miss.join("; "));

  var tcases=[["下午三点","15:00"],["三点","03:00"],["下午三点半","15:30"],["上午10:00","10:00"],["晚上8点","20:00"],
    ["中午12点","12:00"],["下午2点15分","14:15"],["早上八点","08:00"],["15:30","15:30"],["下午4点","16:00"],
    ["晚上七点半","19:30"],["第八节课",null],["下午第三节课",null]];
  var tp=0, tm=[];
  tcases.forEach(function(c){ var got=API.parseTime(c[0]); if(got===c[1]) tp++; else tm.push(c[0]+" → "+got+" (期望 "+c[1]+")"); });
  ok(tp>=tcases.length-1, "P1 时态矩阵·时间 "+tp+"/"+tcases.length, tm.join("; "));
  ok(API.parseSectionNote("下午第三节课")==="第三节课" && API.parseTime("第三节课")===null, "P1 节次→timeNote 且不返回钟点");

  var dcases=[["一个小时",60],["半小时",30],["一个半小时",90],["45分钟",45],["两个小时",120],["十分钟",10],["1小时",60]];
  dcases.forEach(function(c){ var d=API.parseDuration(c[0]); ok(d && d.minutes===c[1], "P1 时长 "+c[0]+"="+c[1], JSON.stringify(d)); });
  ok(API.parseDuration("三点")===null && API.parseDuration("一点半")===null, "P1 钟点不被当成时长");

  var rc=[["每周一",{freq:"weekly",byDay:[1],interval:1}],["每两周的周三",{freq:"weekly",byDay:[3],interval:2}],["每天",{freq:"daily"}],["每月5号",{freq:"monthly",byMonthDay:[5]}]];
  rc.forEach(function(c){
    var r=API.parseRecurrence(c[0]);
    var good=r && r.freq===c[1].freq && (!c[1].byDay || JSON.stringify(r.byDay)===JSON.stringify(c[1].byDay)) && (!c[1].byMonthDay || JSON.stringify(r.byMonthDay)===JSON.stringify(c[1].byMonthDay)) && (!c[1].interval || r.interval===c[1].interval);
    ok(good, "P1 重复规则 "+c[0], JSON.stringify(r));
  });
  /* resolveTemporal：span/类型/截止语义 */
  var r1=API.resolveTemporal("请于24日-28日前上报材料",B);
  var rg=r1.filter(function(x){return x.kind==="range";})[0];
  ok(rg && rg.span.text==="24日-28日" && rg.start && rg.end && fmt(rg.end)==="2026-12-28" && rg.deadline && rg.deadline.getHours()===23, "P1 resolveTemporal 区间 span+截止日末", JSON.stringify(rg&&{t:rg.span.text,s:fmt(rg.start),e:fmt(rg.end),dh:rg.deadline&&rg.deadline.getHours()}));
  var r2=API.resolveTemporal("明天下午三点开会，开一个小时",B);
  var kinds=r2.map(function(x){return x.kind;});
  ok(kinds.indexOf("date")>=0 && kinds.indexOf("time")>=0 && kinds.indexOf("duration")>=0 && r2.filter(function(x){return x.kind==="duration";})[0].duration===60, "P1 resolveTemporal 日期/时间/时长组合", JSON.stringify(kinds));
  var r3=API.resolveTemporal("12月28日下午第三节课开家长会",B);
  var sec=r3.filter(function(x){return x.kind==="section";})[0];
  ok(sec && sec.note==="第三节课" && sec.time===null, "P1 resolveTemporal 节次不产钟点", JSON.stringify(sec));
  var r4=API.resolveTemporal("每周一早上交教案",B);
  var rec=r4.filter(function(x){return x.kind==="recurrence";})[0];
  ok(rec && rec.recurrence.freq==="weekly" && fmt(rec.start)==="2026-12-28", "P1 resolveTemporal 重复规则落到下一次日期", JSON.stringify(rec&&{s:fmt(rec.start),r:rec.recurrence}));
  var r5=API.resolveTemporal("本周内把材料交了",B);
  ok(r5[0] && r5[0].kind==="range" && fmt(r5[0].end)==="2026-12-27" && r5[0].deadline, "P1 resolveTemporal 本周内 → 周日截止", JSON.stringify(r5[0]&&{e:fmt(r5[0].end)}));
})();

/* ============ C. P1：篇章角色与裁决 ============ */
(function(){
  function role(s){ return API.classifyClauseRole(s,"notice"); }
  ok(role("一、奖励对象：家庭困难学生")==="policy", "P1 角色：奖励对象=policy", role("一、奖励对象：家庭困难学生"));
  ok(role("获奖学生每人按300元标准发放奖学金，并颁发荣誉证书。")==="amount", "P1 角色：金额/证书=amount", role("获奖学生每人按300元标准发放奖学金，并颁发荣誉证书。"));
  ok(role("学校将张榜公示，并利用学期结业式对获奖学生进行颁奖表彰")==="school_followup", "P1 角色：校方后续=school_followup", role("学校将张榜公示，并利用学期结业式对获奖学生进行颁奖表彰"));
  ok(role("请班主任于24日-28日前上报申请学生情况")==="action", "P1 角色：祈使上报=action", role("请班主任于24日-28日前上报申请学生情况"));
  ok(role("各位班主任：")==="recipient" || role("各位班主任")==="recipient", "P1 角色：称呼=recipient");
  ok(role("下周三下午几点开会？")==="question", "P1 角色：疑问=question");
  ok(API.classifyDocType("各位班主任：本周工作安排如下：\n1. 请于12月28日前上报报名表。")==="notice", "P1 文档类型：通知");
  ok(API.classifyDocType("会议纪要：会议时间：12月29日下午3点。决议如下。")==="meeting", "P1 文档类型：纪要");
  ok(API.isNoticePolicyClause("学校1月5日公布名单")===true && API.isNoticePolicyClause("请于12月28日前完成选课")===false, "P1 裁决：校方公布名单不成卡，祈使任务保留");
})();

/* ============ D. 文档级金标集（30 篇）：任务集合 F1 / 误成卡率 / 标题残片 ============ */
var docEval=(function(){
  var docs=JSON.parse(fs.readFileSync(path.join(ROOT,"tests","gold_docs_v4.json"),"utf8"));
  var BASE=new Date(2026,11,24,10,0,0);
  var tp=0, fp=0, fn=0, badDoc=0, noTaskDocs=0, falseCardDocs=0, frag=0, titleTotal=0, titleExact=0, misses=[];
  docs.forEach(function(doc){
    var got=API.parseAllDetail(doc.text,BASE,{}).tasks;
    var exp=doc.expect||[];
    if(!exp.length){ noTaskDocs++; if(got.length) falseCardDocs++; }
    var used=[];
    exp.forEach(function(e){
      var idx=-1;
      for(var i=0;i<got.length;i++){
        if(used.indexOf(i)>=0) continue;
        var t=got[i];
        if(t.title===e.title){ idx=i; break; }
      }
      if(idx>=0){
        used.push(idx); tp++;
        titleExact++; titleTotal++;
        var t=got[idx];
        var dateOk=("date" in e)?((t.date||null)===(e.date||null)):true;
        var timeOk=("time" in e)?((t.time||null)===(e.time||null)):true;
        var placeOk=("place" in e)?((t.place||null)===(e.place||null)):true;
        var asgOk=("assignee" in e)?((t.assignee||null)===(e.assignee||null)):true;
        if(!(dateOk&&timeOk&&placeOk&&asgOk)){ misses.push(doc.id+" "+e.title+" 槽位 "+JSON.stringify({d:t.date,tm:t.time,pl:t.place,a:t.assignee})+" 期望 "+JSON.stringify(e)); }
      } else {
        fn++; titleTotal++;
        misses.push(doc.id+" 缺任务「"+e.title+"」 got="+JSON.stringify(got.map(function(x){return [x.title,x.date,x.time,x.assignee];})));
      }
    });
    got.forEach(function(t,i){
      if(used.indexOf(i)<0){
        fp++;
        misses.push(doc.id+" 多出卡片「"+t.title+"」");
      }
      if(/\d{1,2}\s*月|\d{1,2}\s*[日号]|^\d{1,2}(?:前|$)/.test(t.title)) frag++;
    });
  });
  var prec=tp/(tp+fp||1), rec=tp/(tp+fn||1), f1=2*prec*rec/(prec+rec||1);
  var falseRate=noTaskDocs?falseCardDocs/noTaskDocs:0;
  return {docs:docs.length,tp:tp,fp:fp,fn:fn,f1:f1,precision:prec,recall:rec,falseRate:falseRate,frag:frag,titleExact:titleExact,titleTotal:titleTotal,misses:misses};
})();
(function(){
  ok(docEval.f1>=0.90, "P1 文档级金标任务集合 F1 ≥ 0.90（" + docEval.f1.toFixed(3) + "，TP"+docEval.tp+" FP"+docEval.fp+" FN"+docEval.fn+"）", docEval.misses.join(" | "));
  ok(docEval.frag===0, "P1 文档级金标标题无数字残片（"+docEval.frag+"）", docEval.misses.join(" | "));
  ok(docEval.falseRate<=0.05 || docEval.falseRate<=1/21, "P1 无任务文档误成卡率 ≤5%（"+docEval.falseRate.toFixed(3)+"）");
})();

/* ============ E. P2：mini 1090K 文档级 OOD + 否决机制 ============ */
(function(){
  ok(MODEL.v==="argus-mini-1090k" && MODEL.params>1000000, "P2 mini 1090K 参数量 > 100 万（"+MODEL.params+"）");
  ok(API.ArgusModel.isReady(), "P2 mini 1090K 在解析器中加载成功");
  /* OOD 抽样 90 条（v4_eval）任务/非任务二分类 */
  var rows=fs.readFileSync(path.join(ROOT,"tools","data","v4_eval.jsonl"),"utf8").split("\n").filter(Boolean).map(function(l){ return JSON.parse(l); });
  var step=Math.max(1,Math.floor(rows.length/90));
  var n=0, correct=0, falseNeg=0, falsePos=0;
  for(var i=0;i<rows.length && n<90;i+=step){
    var r=rows[i]; var p=API.ArgusModel.predictM1(r.text);
    var predTask=p.pTask>=0.5, goldTask=r.label==="task";
    n++;
    if(predTask===goldTask) correct++;
    else if(goldTask) falseNeg++; else falsePos++;
  }
  ok(correct/n>=0.90, "P2 mini 1090K OOD 抽样可执行性判断 ≥90%（"+correct+"/"+n+"）", "FN"+falseNeg+" FP"+falsePos);
  /* 否决：低置信规则卡被降级为待确认，不删除；高置信守卫卡不受影响 */
  var ts=[
    {id:"x1",title:"食堂今天有包子",raw:"食堂今天有包子",date:null,time:null,_argus:{tier:"mid",why:["开放候选"],score:1}},
    {id:"x2",title:"交教案",raw:"明天交教案",date:"2026-12-25",time:null,_argus:{tier:"high",why:["守卫命中"],score:3}}
  ];
  var r=API.argusModelAssist(ts,[],"2026-12-24");
  ok(r.tasks.length===2, "P2 否决不删除任务（3 态：成卡/待确认/非任务）");
  ok(r.tasks[0]._argus.veto===true && r.tasks[0]._argus.tier==="mid" && r.tasks[0].needsReview===true, "P2 mini 否决低置信规则卡→降级待确认", JSON.stringify(r.tasks[0]._argus));
  ok(r.tasks[1]._argus.veto!==true && r.tasks[1]._argus.tier==="high", "P2 守卫高置信卡不被否决");
  /* 当前解析出的政策条款不再成卡（与模型训练语料一致） */
  ["奖励对象：家庭困难学生","获奖学生每人按300元标准发放奖学金，并颁发荣誉证书","学校将张榜公示"].forEach(function(s){
    ok(tasks(s).length===0, "P2 非任务/政策句不成卡："+s.slice(0,10), JSON.stringify(tasks(s).map(function(x){return x.title;})));
  });
})();

/* ============ 输出 ============ */
if(docEval.misses.length) console.log("文档级金标差异（供参考）：\n  "+docEval.misses.join("\n  "));
console.log("========================================");
console.log("Argus 4.0.0 V4 测试结果： "+passed+" 通过 / "+failed+" 失败");
if(failed){ console.log("---- 失败项 ----"); failures.forEach(function(f,i){ console.log((i+1)+". "+f); }); process.exit(1); }
console.log("全部通过 ✓");
console.log("DOC_EVAL "+JSON.stringify({docs:docEval.docs,f1:+docEval.f1.toFixed(4),precision:+docEval.precision.toFixed(4),recall:+docEval.recall.toFixed(4),falseRate:+docEval.falseRate.toFixed(4),frag:docEval.frag}));
