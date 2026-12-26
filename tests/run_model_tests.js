/* 日格 Argus 3.6 端侧小模型 mini + mini 补位 + 反馈闭环测试（无依赖）
 * 运行：node tests/run_model_tests.js
 * 覆盖：权重文件规格、JS 推理与训练端一致性、槽位输出、影子只记录不改结果、缺失权重降级、静态接入检查。
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
if(blocks.length<2) throw new Error("index.html 缺少两个 <script> 块");
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");
var MODEL=require(path.join(ROOT,"argus-model.js"));

var passed=0, failed=0, failures=[];
function ok(cond,name,extra){ if(cond) passed++; else { failed++; failures.push(name+(extra?" :: "+extra:"")); } }
function makeEnv(){
  var store={};
  var ctx={
    console:console, Date:Date, Math:Math, JSON:JSON, parseInt:parseInt, parseFloat:parseFloat,
    isNaN:isNaN, Number:Number, String:String, Array:Array, Object:Object, RegExp:RegExp, Error:Error,
    Float32Array:Float32Array, Uint8Array:Uint8Array, Int8Array:Int8Array,
    localStorage:{getItem:function(k){return Object.prototype.hasOwnProperty.call(store,k)?store[k]:null;},
      setItem:function(k,v){store[k]=String(v);},removeItem:function(k){delete store[k];}},
    __store:store
  };
  vm.createContext(ctx);
  vm.runInContext(parserSrc+";this.__api={ArgusModel:ArgusModel,parseAll:parseAll,parseAllDetail:parseAllDetail,argusShadowStats:argusShadowStats,argusShadowData:argusShadowData,argusShadowClear:argusShadowClear,argusAssistOn:argusAssistOn,argusAssistSet:argusAssistSet,argusShadowSummaryText:argusShadowSummaryText,ARGUS_RULES:ARGUS_RULES,feedbackRecord:feedbackRecord,feedbackRecordTask:feedbackRecordTask,feedbackRecordReject:feedbackRecordReject,feedbackStats:feedbackStats,feedbackExportJSONL:feedbackExportJSONL,Personal:Personal};",ctx);
  return ctx;
}
var BASE=new Date(2026,11,14);

/* 1. 权重文件规格与静态接入 */
(function(){
  var raw=fs.readFileSync(path.join(ROOT,"argus-model.js"),"utf8");
  ok(raw.length>20000 && raw.length<3000*1024,"权重文件体积合理（约 "+Math.round(raw.length/1024)+" KB，3MB 内）",raw.length);
  ok(MODEL.v==="argus-mini-1770k","模型版本 argus-mini-1770k（按参数命名）",MODEL.v);
  ok(MODEL.m1 && MODEL.m2 && MODEL.labels.length===8 && MODEL.tags.length===9,"模型结构完整");
  ok(!!MODEL.vocab && MODEL.vocab.length>1000 && MODEL.unk_rows>0,"0.4 模型带显式字符词表与 UNK 桶");
  ok(MODEL.m1.pool==="maxmean" && MODEL.m1.convs && MODEL.m1.convs.length===3,"0.4 M1：maxmean 池化 + 三卷积核");
  ok(MODEL.m2.convs && MODEL.m2.convs.length===3 && MODEL.m2.residual===true,"0.4 M2：三层空洞卷积 + 残差");
  ok(MODEL.params>=1500000 && MODEL.params<=2200000,"参数量已扩展到约 177 万（1.5–2 倍区间，"+MODEL.params+"）",MODEL.params);
  ok(!/XMLHttpRequest|fetch\(|WebSocket|navigator\.sendBeacon/.test(raw),"权重文件不含任何联网行为");
  ok(/<script defer src="\.\/argus-model\.js\?v=1770k"><\/script>/.test(html),"index.html 以带版本号地址 defer 引入权重文件");
  var sw=fs.readFileSync(path.join(ROOT,"sw.js"),"utf8");
  ok(sw.indexOf("./argus-model.js?v=1770k")>=0 && sw.indexOf("rige-pwa-v4-1-0")>=0 && sw.indexOf('cache: "reload"')>=0 && sw.indexOf("precacheOne")>=0,"Service Worker 预缓存带版本权重、安装强制刷新并升版本");
  var rules=makeEnv().__api.ARGUS_RULES.filter(function(r){ return r.id==="R079"||r.id==="R080"||r.id==="R081"||r.id==="R082"; });
  ok(rules.length===4,"ARGUS_RULES 登记 R079-R082");
  var rules3=makeEnv().__api.ARGUS_RULES.filter(function(r){ return r.id==="R086"||r.id==="R087"; });
  ok(rules3.length===2 && rules3[0].since==="3.3" && rules3[1].since==="3.3","ARGUS_RULES 登记 R086-R087（3.3）");
})();

/* 2. 缺失权重：自动降级，规则与影子记录都不受影响 */
(function(){
  var env=makeEnv(), A=env.__api;
  ok(!A.ArgusModel.isReady(),"未加载权重时 isReady=false");
  ok(A.ArgusModel.predictM1("明天交教案")===null,"未加载时 predictM1 返回 null");
  var res=A.parseAllDetail("明天下午三点到教务处交教案",BASE,{});
  ok(res.tasks.length===1 && res.tasks[0].title.indexOf("教案")>=0,"未加载权重时解析照常",JSON.stringify(res.tasks.map(function(t){return t.title;})));
  ok(!env.__store["rige_model_shadow_v1"],"未加载权重时不产生影子记录");
})();

/* 3. 加载权重与 JS/Python 一致性 */
var env=makeEnv(), A=env.__api;
ok(A.ArgusModel.load(MODEL)===true,"权重加载成功");
ok(A.ArgusModel.isReady(),"加载后 isReady=true");
ok(A.ArgusModel.info().version==="argus-mini-1770k","info 返回迷你模型标识");
(function(){
  var fx=JSON.parse(fs.readFileSync(path.join(ROOT,"tools","model_fixtures.json"),"utf8"));
  var labelOk=0, probMax=0, tagOk=0, tagTot=0, tagExact=0;
  fx.forEach(function(f){
    var r=A.ArgusModel.predictM1(f.text);
    if(r.label===f.expLabel) labelOk++;
    f.probs.forEach(function(p,i){ probMax=Math.max(probMax,Math.abs(p-r.probsArr[i])); });
    var m2=A.ArgusModel.predictM2(f.text);
    var ex=true;
    f.expTags.forEach(function(t,i){ tagTot++; if(m2.tags[i]===t) tagOk++; else ex=false; });
    if(ex) tagExact++;
  });
  ok(labelOk===fx.length,"JS 推理标签与 Python 量化模型完全一致（" + labelOk + "/" + fx.length + "）",labelOk);
  ok(probMax<0.002,"JS 推理概率与 Python 最大误差 "+probMax.toFixed(6)+" < 0.002",probMax);
  ok(tagOk===tagTot && tagExact===fx.length,"M2 BIO 标签逐字一致（" + tagOk + "/" + tagTot + "）",(tagOk,tagTot));
})();

/* 4. 模型泛化样例与槽位 */
(function(){
  var t1=A.ArgusModel.predictM1("明天下午三点到教务处交教案");
  ok(t1.label==="task" && t1.pTask>=0.8,"M1：明确任务判为 task（"+Math.round(t1.pTask*100)+"%）",t1.label);
  var s1=A.ArgusModel.predictM2("明天下午三点到教务处交教案");
  ok(s1.spans.DATE.indexOf("明天")>=0 && s1.spans.TIME.indexOf("下午三点")>=0 && s1.spans.PLACE.indexOf("教务处")>=0 && s1.spans.CORE.join("").indexOf("交教案")>=0,
     "M2：时间/地点/核心槽位正确",JSON.stringify(s1.spans));
  var t2=A.ArgusModel.predictM1("如果下雨就不去了");
  ok(t2.label==="hypothesis" && t2.pTask<0.2,"M1：假设句判为 hypothesis",t2.label+"/"+t2.pTask);
  var t3=A.ArgusModel.predictM1("孩子发烧了");
  ok(t3.label!=="task" && t3.pTask<0.5,"M1：症状陈述不判为任务",t3.label+"/"+t3.pTask);
  var t4=A.ArgusModel.predictM1("下周三下午把名单发给王老师");
  ok(t4.label==="task","M1：未见组合仍判为任务",t4.label);
})();

/* 5. 影子模式：只观察不改结果，落盘与统计正确 */
(function(){
  A.argusShadowClear();
  var text="明天下午三点到教务处交教案，孩子发烧了，如果下雨就不去了";
  var plain=A.parseAll(text,BASE,{});
  var res=A.parseAllDetail(text,BASE,{});
  ok(JSON.stringify(plain.map(function(t){return [t.title,t.date,t.time,t.place,t.anchor];}))===
     JSON.stringify(res.tasks.map(function(t){return [t.title,t.date,t.time,t.place,t.anchor];})),
     "影子模式不改变解析结果",JSON.stringify(res.tasks.map(function(t){return t.title;})));
  var st=A.argusShadowStats();
  ok(st.parses===1 && st.clauses>=3,"影子统计记录解析次数与分句数",JSON.stringify(st));
  ok(st.taskAgree+st.taskRuleOnly+st.taskModelOnly===st.clauses,"任务判定三类计数守恒",JSON.stringify(st));
  ok(!!env.__store["rige_model_shadow_v1"],"影子记录落盘 localStorage");
  var d=A.argusShadowData();
  ok(Array.isArray(d.records) && d.records.every(function(r){ return typeof r.text==="string" && typeof r.ruleTask==="boolean" && typeof r.modelLabel==="string" && typeof r.modelP==="number"; }),
     "分歧记录字段完整",JSON.stringify((d.records||[])[0]||null));
  A.parseAllDetail("去洗车",BASE,{});
  var raw=env.__store["rige_model_shadow_v1"];
  ok(raw.indexOf("去洗车")>=0 && A.argusShadowData().records.some(function(r){ return r.diffTask===true && r.text==="去洗车"; }),
     "影子记录保存分歧分句与任务判定差异");
  // 连续解析：记录条数有上限，统计累积
  for(var i=0;i<8;i++) A.parseAllDetail("要不要买点水果，我考虑一下，今天食堂的红烧肉真好吃",BASE,{});
  var st2=A.argusShadowStats();
  ok(st2.parses===10 && st2.clauses>=st.clauses+24,"连续解析持续累积统计",JSON.stringify(st2));
  ok((A.argusShadowData().records||[]).length<=60,"分歧记录最多保留 60 条");
  A.argusShadowClear();
  var st3=A.argusShadowStats();
  ok(st3.clauses===0 && st3.parses===0 && !env.__store["rige_model_shadow_v1"],"清空影子记录生效");
})();

/* 5.5 模型补位：规则漏掉的片段由模型补成待确认候选，可关闭，不碰规则结果 */
(function(){
  ok(A.argusAssistOn()===true,"mini 补位默认开启");
  var hi=A.parseAllDetail("明天下午三点到教务处交教案",BASE,{});
  ok(hi.tasks.length===1 && hi.tasks[0].title==="交教案" && hi.tasks[0]._argus && hi.tasks[0]._argus.tier==="high",
     "守卫高置信任务保持原样，不被 mini 改写",JSON.stringify(hi.tasks.map(function(t){return [t.title,t._argus&&t._argus.tier];})));
  var as=A.parseAllDetail("去洗车",BASE,{});
  ok(as.tasks.length===1 && as.tasks[0].title==="洗车" && as.tasks[0]._argus.tier==="mid" && /mini 补位/.test(as.tasks[0]._argus.why.join("")),
     "mini 高置信补位生成待确认候选（不默认勾选）",JSON.stringify(as.tasks.map(function(t){return [t.title,t._argus];})));
  ok(as.leftovers.length===0,"已被 mini 补位的片段不重复留在未识别区");
  var ny=A.parseAllDetail("去学滑雪",BASE,{});
  ok(ny.tasks.length===1 && ny.tasks[0].title==="学滑雪" && ny.tasks[0]._argus.tier==="mid",
     "mini 补位生成干净标题（去学滑雪→学滑雪）",JSON.stringify(ny.tasks[0]&&[ny.tasks[0].title,ny.tasks[0].date]));
  var noise=A.parseAllDetail("根据学校规定，教案每月检查一次",BASE,{});
  ok(noise.tasks.length===0 && noise.leftovers.length===1,"守门条件挡住制度类噪声");
  var canteen=A.parseAllDetail("今天食堂加了红烧肉，味道不错，大家可以去试试",BASE,{});
  ok(canteen.tasks.length===0,"守门条件挡住食堂通知类噪声");
  var nyear=A.parseAllDetail("元旦去泡温泉",BASE,{});
  ok(nyear.tasks.length===1 && nyear.tasks[0].title==="泡温泉" && nyear.tasks[0].date==="2027-01-01",
     "守卫 3.2 识别节日日期（元旦去泡温泉→泡温泉，2027-01-01）",JSON.stringify(nyear.tasks.map(function(t){return [t.title,t.date,t._argus&&t._argus.tier];})));
  var junk=A.parseAllDetail("后勤处",BASE,{});
  ok(junk.tasks.length===0 && junk.leftovers.length===1,"守门条件挡住无动作碎片");
  A.argusAssistSet(false);
  var off=A.parseAllDetail("去洗车",BASE,{});
  ok(off.tasks.length===0 && off.leftovers.length===1,"关闭 mini 补位后回到纯影子观察");
  A.argusAssistSet(true);
  var sum=A.argusShadowSummaryText();
  ok(/观察分句 /.test(sum) && /mini 补位/.test(sum) && /守卫独判/.test(sum) && /守卫：/.test(sum) && /差异：/.test(sum),"复制摘要包含统计、命名与补位状态",sum.slice(0,80));
})();

/* 5.6 3.1 用户反馈六条分歧与噪声守门 */
(function(){
  var q1=A.ArgusModel.predictM1("周四完成学习通网上教研"), s1=A.ArgusModel.predictM2("周四完成学习通网上教研");
  ok(q1.label==="task" && q1.pTask>=0.85,"mini 早期：完成网上教研判为任务（"+Math.round(q1.pTask*100)+"%）");
  ok(s1.spans.DATE.indexOf("周四")>=0 && s1.spans.CORE.join("").indexOf("教研")>=0,"mini 早期：日期与核心槽位覆盖教研",JSON.stringify(s1.spans));
  var s2=A.ArgusModel.predictM2("下周四完成社团学习评价表");
  ok(s2.spans.PLACE.length===0 && s2.spans.CORE.join("").indexOf("评价表")>=0,"mini 早期：社团学习评价表不误标地点",JSON.stringify(s2.spans));
  var q2=A.ArgusModel.predictM1("明天吃一顿费大厨");
  ok(q2.label==="task" && q2.pTask>=0.85,"mini 早期：外食计划判为任务（"+Math.round(q2.pTask*100)+"%）");
  var q3=A.ArgusModel.predictM1("时长约10分钟");
  ok(q3.label!=="task" && q3.pTask<0.5,"mini 早期：时长约10分钟不判任务",q3.label+"/"+q3.pTask);
  var q4=A.ArgusModel.predictM1("数学组有主题式教研案例展示交流环节");
  ok(q4.label!=="task" && q4.pTask<0.5,"mini 早期：描述性活动介绍不判任务",q4.label+"/"+q4.pTask);
  var q5=A.ArgusModel.predictM1("我等你消息给我打电话就行");
  ok(q5.label!=="task" && q5.pTask<0.5,"mini 早期：客套安排不判任务",q5.label+"/"+q5.pTask);
  var noise1=A.parseAllDetail("要去的直接接在后面",BASE,{});
  ok(noise1.tasks.length===0 && noise1.leftovers.length===0,"3.1 守门：接龙尾巴不补位也不进未识别",JSON.stringify(noise1));
  var noise2=A.parseAllDetail("还是在妇幼保健院",BASE,{});
  ok(noise2.tasks.length===0 && noise2.leftovers.length===0,"3.1 守门：设施位置碎片不补位",JSON.stringify(noise2));
  var noise3=A.parseAllDetail("你去一趟",BASE,{});
  ok(noise3.tasks.length===0,"3.1 守门：无宾语泛指令“你去一趟”不补位",JSON.stringify(noise3));
})();

/* 5.7 mini 真实任务句样例：任务意图与槽位 */
(function(){
  var t1=A.ArgusModel.predictM1("周末抽空在眼镜店验光配镜。");
  ok(t1.label==="task","0.4 M1：真实任务句判为 task",t1.label+"/"+t1.pTask);
  var s1=A.ArgusModel.predictM2("周末抽空在眼镜店验光配镜。");
  ok(s1.spans.DATE.join("").indexOf("周末")>=0 && s1.spans.PLACE.indexOf("眼镜店")>=0 && s1.spans.CORE.join("").indexOf("验光配镜")>=0,
     "0.4 M2：时间/地点/核心槽位对齐真实标注",JSON.stringify(s1.spans));
  var t2=A.ArgusModel.predictM1("记一下，1月6号下午四点去学校自习室自习，别又忘了。");
  ok(t2.label==="task" && t2.pTask>=0.85,"0.4 M1：复合口语句高置信判为 task",t2.label+"/"+t2.pTask);
  var s2=A.ArgusModel.predictM2("记一下，1月6号下午四点去学校自习室自习，别又忘了。");
  ok(s2.spans.DATE.indexOf("1月6号")>=0 && s2.spans.TIME.indexOf("下午四点")>=0 && s2.spans.CORE.length>0,
     "0.4 M2：复合句日期/时间/核心槽位",JSON.stringify(s2.spans));
  var t3=A.ArgusModel.predictM1("周末抽空在眼镜店验光配镜");
  var s3=A.ArgusModel.predictM2("周末抽空在眼镜店验光配镜");
  ok(s3.spans.DATE.length>0 && s3.spans.PLACE.indexOf("眼镜店")>=0 && t3.label==="task","0.4 无标点句同样稳定",t3.label+JSON.stringify(s3.spans));
})();

/* 5.8 反馈闭环：确认/改标题/拒绝写本地，去重，导出 JSONL（label + shadow） */
(function(){
  var fe=makeEnv(), F=fe.__api;
  ok(F.ArgusModel.load(MODEL)===true,"反馈测试上下文加载 mini 权重");
  F.feedbackRecordTask("明天下午到教务处交教案",{title:"交教案",date:"2026-12-15",time:"14:00",place:"教务处"},"manual");
  var st=F.feedbackStats();
  ok(st.items===1 && st.task===1 && st.reject===0,"反馈记录：确认任务写入本机",JSON.stringify(st));
  F.feedbackRecordTask("明天下午到教务处交教案",{title:"交教案",date:"2026-12-15",time:"14:00",place:"教务处"},"edit");
  st=F.feedbackStats();
  ok(st.items===1 && fe.__store["rige_feedback_v1"].indexOf('"edit"')>=0,"同一句同一标签去重并更新来源",st.items);
  F.feedbackRecordReject("今天食堂加了红烧肉");
  F.feedbackRecordReject("今天食堂加了红烧肉");
  st=F.feedbackStats();
  ok(st.items===2 && st.task===1 && st.reject===1,"拒绝记录写入并去重",JSON.stringify(st));
  ok(F.feedbackRecord({text:"x",label:"task"})===false,"过短文本不入反馈库");
  ok(F.feedbackRecordTask("明天下午到教务处交教案",null)===false,"缺少任务对象不崩溃");
  var jsonl=F.feedbackExportJSONL();
  var lines=jsonl.trim().split("\n").map(function(x){return JSON.parse(x);});
  var labels=lines.filter(function(x){return x.kind==="label";});
  ok(labels.length===2,"导出 JSONL 含两条 label",labels.length);
  ok(labels.some(function(x){return x.label==="task" && x.text==="明天下午到教务处交教案" && x.title==="交教案" && x.place==="教务处";}) &&
     labels.some(function(x){return x.label==="not_task" && x.text==="今天食堂加了红烧肉" && x.source==="reject";}),
     "导出字段可被训练脚本识别",JSON.stringify(labels));
  F.argusShadowClear();
  F.parseAllDetail("去洗车",BASE,{});
  var jsonl2=F.feedbackExportJSONL();
  var shadowLines=jsonl2.trim().split("\n").map(function(x){return JSON.parse(x);}).filter(function(x){return x.kind==="shadow";});
  ok(shadowLines.length>=1 && typeof shadowLines[0].modelP==="number" && shadowLines[0].diff && typeof shadowLines[0].diff.task==="boolean",
     "导出 JSONL 同时带影子分歧（只作 hard 样本）",shadowLines.length);
})();

/* 6. 在七套语料上跑影子对照（只统计，不改回归结果） */
(function(){
  A.argusShadowClear();
  var files=["suite1.json","suite2.json","suite4.json"];
  var n=0;
  files.forEach(function(fn){
    var cases=JSON.parse(fs.readFileSync(path.join(__dirname,"corpus7",fn),"utf8"));
    cases.slice(0,45).forEach(function(c){
      var base=new Date(2026,10,24);
      A.parseAllDetail(c.text,base,{grades:"二年级,五年级",subject:"数学",classes:"二2班,五3班"});
      n++;
    });
  });
  var st=A.argusShadowStats();
  ok(st.parses===n && st.clauses>100,"语料回放产生影子统计（"+st.clauses+" 分句）",JSON.stringify(st));
  ok(st.taskAgreeRate>=50 && st.taskAgreeRate<=100,"任务一致率在合理区间（"+st.taskAgreeRate+"%）",st.taskAgreeRate);
  console.log("    影子抽样：分句 "+st.clauses+"，任务一致 "+st.taskAgreeRate+"%（守卫独判 "+st.taskRuleOnly+" / mini 独判 "+st.taskModelOnly+"），日期差异 "+st.dateDiff+"，时间差异 "+st.timeDiff+"，地点差异 "+st.placeDiff+"，标题差异 "+st.titleDiff+"，分歧记录 "+st.recordCount+" 条");
  A.argusShadowClear();
})();

console.log("========================================");
console.log("Argus 4.1.0 mini 1770K 测试结果： "+passed+" 通过 / "+failed+" 失败");
if(failed){ console.log("---- 失败项 ----"); failures.forEach(function(f,i){ console.log((i+1)+". "+f); }); }
else console.log("全部通过 ✓");
process.exit(failed?1:0);
