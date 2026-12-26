/* 日格 Argus 2.2 回归与专项测试（无依赖，模型专项见 run_model_tests.js）
 * 运行：node tests/run_tests.js
 * 原理：从 index.html 提取第一个 <script>（解析器块），在 Node vm 中运行；
 *      与交接材料一致，解析器不依赖 DOM，可独立回归。
 */
var fs=require("fs"), path=require("path"), vm=require("vm");
var ROOT=path.resolve(__dirname,"..");
var html=fs.readFileSync(path.join(ROOT,"index.html"),"utf8");
var blocks=html.match(/<script>[\s\S]*?<\/script>/g)||[];
if(blocks.length<2) throw new Error("index.html 缺少两个 <script> 块");
var parserSrc=blocks[0].replace(/^<script>/,"").replace(/<\/script>$/,"");

function makeEnv(){
  var store={};
  var ctx={
    console:console, Date:Date, Math:Math, JSON:JSON,
    parseInt:parseInt, parseFloat:parseFloat, isNaN:isNaN, Number:Number,
    String:String, Array:Array, Object:Object, RegExp:RegExp, Error:Error,
    localStorage:{
      getItem:function(k){ return Object.prototype.hasOwnProperty.call(store,k)?store[k]:null; },
      setItem:function(k,v){ store[k]=String(v); },
      removeItem:function(k){ delete store[k]; }
    },
    __store:store
  };
  vm.createContext(ctx);
  vm.runInContext(parserSrc+";this.__api={parseAll:parseAll,parseAllDetail:parseAllDetail,isTaskish:isTaskish,isTaskishLegacy:isTaskishLegacy,analyzeOpenClause:analyzeOpenClause,cleanSegment:cleanSegment,titleOf:titleOf,smartTitleOf:smartTitleOf,parseDate:parseDate,parseTime:parseTime,parsePlace:parsePlace,Personal:Personal,ARGUS_RULES:ARGUS_RULES,isNotice:isNotice};",ctx);
  return ctx;
}
var BASE=new Date(2026,11,14); // 2026-12-14 周一
var env=makeEnv(), API=env.__api;

var passed=0, failed=0, failures=[];
function ok(cond, name, extra){
  if(cond){ passed++; }
  else{ failed++; failures.push(name+(extra?" :: "+extra:"")); }
}
function eq(a,b){ return JSON.stringify(a)===JSON.stringify(b); }
function parse(text, base){ return API.parseAllDetail(text, base||BASE, {}); }
function tasks(text, base){ return parse(text,base).tasks; }
function titles(text, base){ return tasks(text,base).map(function(t){ return t.title; }); }
function has(arr, part){ return arr.some(function(x){ return String(x).indexOf(part)>=0; }); }

/* ============ 1. 既有能力回归（交接材料与 2.0 注释中的代表语料） ============ */
(function(){
  var ts=tasks("明天买菜，充电，交电费");
  ok(ts.length===3,"多任务：明天买菜/充电/交电费 拆成 3 条",JSON.stringify(titles("明天买菜，充电，交电费")));
  ok(has(titles("明天买菜，充电，交电费"),"交电费"),"多任务：交电费标题");
  ok(ts.every(function(t){ return t.date==="2026-12-15"; }),"多任务：三条共享明天日期");

  var t1=tasks("写感想，明天下班前发给我");
  ok(t1.length===1,"交付从句并回主任务：写感想 只出 1 条",JSON.stringify(t1.map(function(x){return x.title;})));
  ok(t1[0] && t1[0].date==="2026-12-15" && t1[0].time==="17:30","交付从句并回主任务：期限并入",JSON.stringify(t1[0]&&[t1[0].date,t1[0].time]));

  var t2=tasks("明天，不对，后天去儿保");
  ok(t2.length===1 && t2[0].date==="2026-12-16","口语自我纠正：明天不对后天→12-16",JSON.stringify(t2.map(function(x){return [x.title,x.date];})));

  var t3=tasks("本周二打印社团手册给邵旭峰");
  ok(t3.length===1 && t3[0].date==="2026-12-15" && has([t3[0].title],"打印"),"打印开放对象：本周二打印社团手册",JSON.stringify(t3.map(function(x){return [x.title,x.date];})));

  var t4=tasks("下下周一做黑板报，拍集体学习照片");
  ok(t4.length===2 && t4.every(function(x){ return x.date==="2026-12-28"; }),"学校并列动作：2 条同日期",JSON.stringify(t4.map(function(x){return [x.title,x.date];})));

  var t5=tasks("这周末去把车洗了");
  ok(t5.length===1 && t5[0].date==="2026-12-19" && has([t5[0].title],"洗车"),"周末洗车：12-19 周六 / 洗车",JSON.stringify(t5.map(function(x){return [x.title,x.date];})));

  var t6=tasks("周五充电，周末要用车");
  ok(t6.length===1 && t6[0].title==="充电" && t6[0].date==="2026-12-18","周五充电：背景“周末要用车”不生成卡",JSON.stringify(t6.map(function(x){return [x.title,x.date];})));

  var t7=tasks("下周六的露营，明天之前答复");
  ok(t7.length===1 && t7[0].date==="2026-12-15" && t7[0].title.indexOf("露营")<0,"露营背景日期不抢答：答复落在明天",JSON.stringify(t7.map(function(x){return [x.title,x.date];})));

  var t8=tasks("开会并交材料");
  ok(t8.length===2,"事件+交付：开会并交材料拆 2 条",JSON.stringify(t8.map(function(x){return x.title;})));

  var t9=tasks("疫苗和保养都约在后天");
  ok(t9.length===2 && t9.every(function(x){ return x.date==="2026-12-16"; }),"并列预约共享日期：疫苗/保养 2 条",JSON.stringify(t9.map(function(x){return [x.title,x.date];})));

  var ta=tasks("下周二期中考试，监考表已经发群里了");
  ok(ta.length===1 && ta[0].title==="期中考试" && ta[0].date==="2026-12-22" && ta[0].anchor==="occur","背景已发生子句不吞主任务：期中考试",JSON.stringify(ta.map(function(x){return [x.title,x.date,x.anchor];})));

  var tb=tasks("王老师说明天中午前把名单发给他");
  ok(tb.length===1 && tb[0].title==="发名单" && tb[0].date==="2026-12-15","口语转述+把字句：王老师说明天中午前把名单发给他",JSON.stringify(tb.map(function(x){return [x.title,x.date];})));

  var tc=tasks("明天上午9点前把表格填好上传");
  ok(tc.length===1 && tc[0].title==="填表格" && tc[0].time==="09:00","连动把字句：填好上传→填表格",JSON.stringify(tc.map(function(x){return [x.title,x.time];})));

  var td=tasks("周五下午孩子放假，三点半接");
  ok(td.length===1 && td[0].time==="15:30" && td[0]._argus.tier==="high","跨分句时段继承：三点半→15:30",JSON.stringify(td.map(function(x){return [x.title,x.time];})));

  var te=tasks("这个月电费还没交");
  ok(te.length===1 && te[0].title==="交电费" && te[0]._argus.tier==="mid","待办状态（还没）：交电费",JSON.stringify(te.map(function(x){return [x.title,x._argus];})));

  var tf=tasks("明天上午9点前把表格填好上传");
  ok(tf.every(function(t){ return t._argus&&t._argus.tier==="high"; }),"新开放任务亦可为 high 置信");

  var t10=tasks("明天买菜，充电，交电费");
  ok(t10.every(function(t){ return t._argus && t._argus.tier==="high"; }),"既有规则命中保持 high 置信",JSON.stringify(t10.map(function(t){return t._argus;})));
})();

/* ============ 2. Argus 2.1：开放候选生成（旧规则漏掉的口语与名词句） ============ */
(function(){
  function one(text){
    var r=parse(text); return {r:r, t:r.tasks[0], all:r.tasks};
  }
  var a=one("明早八点校门口集合");
  ok(a.t && a.t.title==="集合" && a.t.time==="08:00" && a.t.place==="校门口" && a.t.date==="2026-12-15","无动词名词句：明早八点校门口集合",JSON.stringify(a.all.map(function(x){return [x.title,x.date,x.time,x.place];})));

  var b=one("周五前教案检查");
  ok(b.t && b.t.date==="2026-12-18" && b.t.anchor==="due","无动词截止句：周五前教案检查",JSON.stringify(b.all.map(function(x){return [x.title,x.date,x.anchor];})));

  var c=one("明天下午社团活动");
  ok(c.t && c.t.title==="社团活动" && c.t.date==="2026-12-15","时间锚点事件：明天下午社团活动",JSON.stringify(c.all.map(function(x){return [x.title,x.date,x.time];})));

  var d=one("周六钢琴课");
  ok(d.t && d.t.title==="钢琴课" && d.t.date==="2026-12-19","时间锚点事件：周六钢琴课",JSON.stringify(d.all.map(function(x){return [x.title,x.date];})));

  var e=one("记得买奶粉");
  ok(e.t && e.t.title==="买奶粉" && e.t.date===null && e.t._argus.tier==="high","无日期义务句：记得买奶粉",JSON.stringify(e.all.map(function(x){return [x.title,x.date,x._argus&&x._argus.tier];})));

  var f=one("别忘了带笔");
  ok(f.t && f.t.title==="带笔" && f.t._argus.tier==="high","句首别忘了：别忘了带笔",JSON.stringify(f.all.map(function(x){return [x.title,x.date,x._argus&&x._argus.tier,x._argus&&x._argus.why];})));

  var g=one("回头把物业费交一下");
  ok(g.t && g.t.title==="交物业费","把字句 + 未知对象/动词：回头把物业费交一下",JSON.stringify(g.all.map(function(x){return [x.title,x.date];})));

  var h=one("下周把绘本还给图书馆");
  ok(h.t && h.t.title==="还绘本" && h.t.date==="2026-12-21","只写周次 + 把字句：下周把绘本还给图书馆",JSON.stringify(h.all.map(function(x){return [x.title,x.date];})));

  var i=one("3月5号前把读书笔记交到教务处");
  ok(i.t && i.t.title==="交读书笔记" && i.t.date==="2027-03-05" && i.t.anchor==="due" && i.t.place==="教务处","把字句+交付地点：交读书笔记到教务处",JSON.stringify(i.all.map(function(x){return [x.title,x.date,x.anchor,x.place];})));

  var j=one("电费该交了");
  ok(j.t && j.t.title==="交电费" && j.t.date===null,"待办状态倒装：电费该交了 → 交电费",JSON.stringify(j.all.map(function(x){return [x.title,x.date];})));

  var k=one("奶粉快没了");
  ok(k.t && k.t._argus && (k.t._argus.tier==="mid"||k.t._argus.tier==="low"),"口语状态句：奶粉快没了 进候选",JSON.stringify(k.all.map(function(x){return [x.title,x._argus];})));

  var l=one("把发票带上");
  ok(l.t && l.t.title==="带发票","短把字句：把发票带上 → 带发票",JSON.stringify(l.all.map(function(x){return [x.title];})));

  var m=one("整理好发我");
  ok(m.t && m.t.raw==="整理好发我","交付对象框架：整理好发我",JSON.stringify(m.all.map(function(x){return [x.title];})));

  var n=parse("老婆说明天下午顺便把快递取了，别忘了给娃买奶粉");
  ok(n.tasks.length===2,"夫妻口语双任务：取快递 + 买奶粉 拆 2 条",JSON.stringify(n.tasks.map(function(x){return [x.title,x.date,x.time];})));
  ok(n.tasks.length===2 && n.tasks[0].title==="取快递" && n.tasks[0].date==="2026-12-15" && n.tasks[0].time==="14:30","夫妻口语：首条取快递含日期时间");
  ok(n.tasks.length===2 && n.tasks[1].title==="给娃买奶粉" && n.tasks[1].date==="2026-12-15","夫妻口语：第二条买奶粉继承明天");

  var o=parse("孩子发烧了，晚上要去医院");
  ok(o.tasks.length===1 && o.tasks[0].raw.indexOf("发烧")<0,"症状叙述不成卡：孩子发烧了被跳过",JSON.stringify(o.tasks.map(function(x){return [x.title,x.raw];})));
})();

/* ============ 3. 闭集排除：叙述 / 疑问 / 假设 / 否定 / 天气 / 闲聊 ============ */
(function(){
  var neg=[
    ["周三家长会已经开过了","过去完成叙述"],
    ["昨天把快递取了","昨天过去"],
    ["不用带笔","否定无需"],
    ["要不要给老师发个消息","商量疑问"],
    ["如果下雨就不去了","假设条件"],
    ["明天会下雨","天气"],
    ["我喜欢看电影","陈述喜好"],
    ["我明天可能要加班","推测语气"],
    ["明天看情况","看情况"],
    ["下周再说","再说"],
    ["好的收到","纯闲聊"],
    ["随便你定","随你"],
    ["今天会翻身了","成长里程碑叙述"]
  ];
  neg.forEach(function(x){
    var r=parse(x[0]);
    ok(r.tasks.length===0,"排除："+x[1]+"（"+x[0]+"）",JSON.stringify(r.tasks.map(function(t){return t.title;})));
  });
  /* 问句请求仍可成任务 */
  var p=parse("能不能帮我带个快递");
  ok(p.tasks.length>=1,"礼貌请求放行：能不能帮我带个快递",JSON.stringify(p.tasks.map(function(t){return t.title;})));
})();

/* ============ 4. 永不静默丢弃：未识别片段与候选分层 ============ */
(function(){
  var r=parse("小蓝本放书包里");
  ok(r.tasks.length===0,"冷启动：小蓝本放书包里 尚未学会→不成卡");
  ok(r.leftovers.length>=1 && r.leftovers[0].indexOf("小蓝本")>=0,"未识别片段回收：小蓝本放书包里",JSON.stringify(r.leftovers));

  var q=parse("要不要给老师发个消息");
  ok(q.leftovers.length===0,"疑问商量不进片段噪音",JSON.stringify(q.leftovers));

  var tiers=parse("明天下午社团活动，我喜欢看电影");
  ok(tiers.tasks.length===1 && tiers.tasks[0]._argus.tier==="high","混合输入：只保留真实任务");
})();

/* ============ 5. Personal Argus：本地个性化学习 ============ */
(function(){
  API.Personal.reset();
  ok(API.Personal.summary().indexOf("还没有学习记录")>=0,"学习初始为空");
  var before=parse("小蓝本放书包里");
  ok(before.tasks.length===0,"学习前：小蓝本放书包里 不成卡");

  var snap=API.Personal.learn({clause:"小蓝本放书包里",title:"带小蓝本",place:"书包",source:"manual"});
  ok(API.Personal.load().exemplars.length===1,"学习写入 exemplar");
  ok(API.Personal.load().lexicon.length>=1,"学习写入个人词典");
  ok(!!env.__store["rige_personal_v1"],"学习落盘 localStorage");

  var after=parse("小蓝本放书包里");
  ok(after.tasks.length===1 && after.tasks[0].title==="带小蓝本" && after.tasks[0]._argus.tier==="high","学习后同句：直接复用标题并置 high",JSON.stringify(after.tasks.map(function(t){return [t.title,t._argus];})));

  /* 近邻泛化：同一说法换标点/空白 */
  var near=parse("小蓝本放书包里！");
  ok(near.tasks.length===1 && near.tasks[0].title==="带小蓝本","学习后近句：标点变化仍命中",JSON.stringify(near.tasks.map(function(t){return t.title;})));

  /* L2 词典：学会新对象词后，新句子里出现即可用于标题 */
  API.Personal.reset();
  var snap2=API.Personal.learn({clause:"把水费交了",title:"交水费",source:"manual"});
  var w1=parse("记得交水费");
  ok(w1.tasks.length>=1 && w1.tasks.some(function(t){return t.title==="交水费";}),"L2 个人词典：记得交水费→交水费",JSON.stringify(w1.tasks.map(function(t){return [t.title,t._argus];})));
  var w2=parse("明天把水费交一下");
  ok(w2.tasks.length>=1 && w2.tasks[0].title==="交水费","L2 个人词典 + 把字句：明天把水费交一下",JSON.stringify(w2.tasks.map(function(t){return [t.title,t.date];})));

  /* L2 地点 */
  API.Personal.learn({clause:"去社团活动室拿材料",title:"拿材料",place:"社团活动室",source:"manual"});
  var pl=parse("明天去社团活动室拿材料");
  ok(pl.tasks.length>=1 && pl.tasks[0].place==="社团活动室","L2 个人地点：社团活动室",JSON.stringify(pl.tasks.map(function(t){return [t.title,t.place];})));

  /* L3 在线打分：相似特征概率上升；负例下降 */
  API.Personal.reset();
  API.Personal.learn({clause:"小蓝本放书包里",title:"带小蓝本",source:"manual"});
  var p1=API.Personal.predict("小蓝本放书包里");
  var p2=API.Personal.predict("小蓝本放讲台上了"); // 注意结尾“了”不妨碍 predict（只算特征）
  var p3=API.Personal.predict("明天天气很好");
  ok(p1>0.5,"L3 在线打分：正例后同句概率>0.5",String(p1));
  ok(p3<0.6,"L3 在线打分：无关句不上升",String(p3));

  /* 撤销学习：restore 快照 */
  var restored=API.Personal.restore(snap);
  ok(restored && API.Personal.load().exemplars.length===0,"撤销学习：恢复快照到学习前");
  API.Personal.restore(snap2);

  /* 改标题学习 */
  var snap3=API.Personal.learnTitle("给娃买奶粉","买奶粉",{date:null,time:null,place:"",anchor:"due"});
  ok(API.Personal.load().lexicon.some(function(x){return x.text==="奶粉";}),"改标题学习：从“买奶粉”学到词典项",JSON.stringify(API.Personal.load().lexicon));
  ok(typeof snap3==="string" && snap3.length>0,"改标题学习返回可撤销快照");

  /* 漏词学习：手动选标题后，下次同句自动识别 */
  API.Personal.reset();
  API.Personal.learn({clause:"周末给阳台的绿萝换盆",title:"给绿萝换盆",source:"manual"});
  var after2=parse("周末给阳台的绿萝换盆");
  ok(after2.tasks.length===1 && after2.tasks[0].title==="给绿萝换盆" && after2.tasks[0].date==="2026-12-19","手动学一次：周末给绿萝换盆 下次自动出卡",JSON.stringify(after2.tasks.map(function(t){return [t.title,t.date];})));

  /* 学习数据导入导出 */
  var exported=API.Personal.exportData();
  ok(exported && exported.exemplars.length===1,"学习数据可导出备份");
  API.Personal.reset();
  API.Personal.importData(exported);
  ok(API.Personal.load().exemplars.length===1,"学习数据可导入恢复");

  /* 内置规则表保持登记 */
  ok(API.ARGUS_RULES && API.ARGUS_RULES.length>=40,"ARGUS_RULES 已登记 2.1 新规则");
})();

/* ============ 5.5 开放句种子集（2.1 新增覆盖面） ============ */
(function(){
  var a=tasks("周三前把教案交到教务处");
  ok(a.length===1 && a[0].title==="交教案" && a[0].date==="2026-12-16","开放：周三前把教案交到教务处",JSON.stringify(a.map(function(t){return [t.title,t.date];})));
  var b=tasks("周末把冬衣收起来");
  ok(b.length===1 && b[0].title==="收冬衣" && b[0].date==="2026-12-19","开放：周末把冬衣收起来",JSON.stringify(b.map(function(t){return [t.title,t.date];})));
  var c=tasks("车该保养了");
  ok(c.length===1 && c[0].title==="保养车","开放：待办状态倒装 车该保养了→保养车",JSON.stringify(c.map(function(t){return t.title;})));
  var d=tasks("明天记得把垃圾分类");
  ok(d.length===1 && d[0].date==="2026-12-15" && d[0].title==="分类垃圾","开放：记得+把字句 标题还原",JSON.stringify(d.map(function(t){return [t.title,t.date];})));
  var e=tasks("月底前续保车险");
  ok(e.length===1 && e[0].date==="2026-12-31" && e[0].title==="续保车险","开放：月底前期限与标题去时间词",JSON.stringify(e.map(function(t){return [t.title,t.date];})));
  var f=tasks("去菜鸟驿站取个件");
  ok(f.length===1 && f[0].title==="取件","开放：去+地点+取件",JSON.stringify(f.map(function(t){return t.title;})));
  var g=tasks("打印店取名片");
  ok(g.length===1 && g[0].title==="取名片","开放：地点+动作 打印店取名片",JSON.stringify(g.map(function(t){return t.title;})));
  var h=tasks("明天去物业交停车费");
  ok(h.length===1 && h[0].date==="2026-12-15" && has([h[0].title],"交停车费"),"开放：去物业交停车费",JSON.stringify(h.map(function(t){return [t.title,t.date];})));
  var i=tasks("周末要去看牙医");
  ok(i.length===1 && i[0].title==="看牙医" && i[0].date==="2026-12-19","开放：口语“要去看牙医”",JSON.stringify(i.map(function(t){return [t.title,t.date];})));
  var j=tasks("下周一家长会要准备发言稿");
  ok(j.length===1 && j[0].date==="2026-12-21" && has([j[0].title],"家长会"),"开放：事件+准备动作收为一张卡",JSON.stringify(j.map(function(t){return [t.title,t.date];})));
  var k=tasks("他说明天来家里修空调");
  ok(k.length===1 && k[0].date==="2026-12-15" && k[0].title.indexOf("他说")<0,"开放：转述主语剥离",JSON.stringify(k.map(function(t){return [t.title,t.date];})));
  var l=tasks("要不要买点水果");
  ok(l.length===0,"排除：要不要…商量句不成卡",JSON.stringify(l.map(function(t){return t.title;})));
  var m=tasks("周三下午娃的舞蹈课停一次");
  ok(m.length===0,"排除：停课通知不成卡",JSON.stringify(m.map(function(t){return t.title;})));
  var n=tasks("家里没米了");
  var pd=parse("家里没米了");
  ok(n.length===0 && pd.leftovers.some(function(x){return x.indexOf("没米")>=0;}),"未识别片段：家里没米了进入 leftovers",JSON.stringify(pd.leftovers));
  var o=tasks("孩子的疫苗本放书包里");
  var pd2=parse("孩子的疫苗本放书包里");
  ok(o.length===0 && pd2.leftovers.some(function(x){return x.indexOf("疫苗本")>=0;}),"未识别片段：疫苗本放书包里进入 leftovers",JSON.stringify(pd2.leftovers));
})();

/* ============ 5.5 3.1 标题与噪声边界（用户反馈六条分歧） ============ */
(function(){
  var a=parse("周末完成学习通网上教研");
  ok(a.tasks.length===1 && a.tasks[0].title==="完成网上教研" && a.tasks[0].date==="2026-12-19",
     "3.1 标题：完成学习通网上教研→完成网上教研",JSON.stringify(a.tasks.map(function(t){return [t.title,t.date];})));
  var b=parse("周四完成学习通网上教研");
  ok(b.tasks.length===1 && b.tasks[0].title==="完成网上教研" && b.tasks[0].date==="2026-12-17",
     "3.1 标题：周四完成学习通网上教研→完成网上教研",JSON.stringify(b.tasks.map(function(t){return [t.title,t.date];})));
  var c=parse("下周四完成社团学习评价表");
  ok(c.tasks.length===1 && c.tasks[0].title==="完成社团学习评价表" && c.tasks[0].date==="2026-12-24" && c.tasks[0].place==="",
     "3.1 复合名词：社团学习评价表不把社团误作地点",JSON.stringify(c.tasks.map(function(t){return [t.title,t.date,t.place];})));
  var d=parse("数学组有主题式教研案例展示交流环节");
  ok(d.tasks.length===0 && d.leftovers.length===0,"3.1 排除：描述性“有……环节”不成卡也不进未识别",JSON.stringify(d));
  var e=parse("我等你消息给我打电话就行");
  ok(e.tasks.length===0 && e.leftovers.length===0,"3.1 排除：客套安排“等你消息…就行”不成卡",JSON.stringify(e));
  var f=parse("时长约10分钟");
  ok(f.tasks.length===0 && f.leftovers.length===0,"3.1 排除：纯时长度量不成卡也不进未识别",JSON.stringify(f));
  var g=parse("明天吃一顿费大厨");
  ok(g.tasks.length===1 && g.tasks[0].title==="吃一顿费大厨" && g.tasks[0].date==="2026-12-15","3.1 外食计划：明天吃一顿费大厨",JSON.stringify(g.tasks.map(function(t){return [t.title,t.date];})));
})();

/* ============ 5.6 守卫 3.2：时间边界 / 把字句 / 并列 / 顺序切分 / 噪声 ============ */
(function(){
  var a=tasks("月底最后一个周五交教案");
  ok(a.length===1 && a[0].date==="2026-12-25" && a[0].title==="交教案","3.2 时间：月底最后一个周五=12-25",JSON.stringify(a.map(function(t){return [t.title,t.date];})));
  var a2=tasks("12月最后一个周五交总结");
  ok(a2.length===1 && a2[0].date==="2026-12-25","3.2 时间：12月最后一个周五=12-25",JSON.stringify(a2.map(function(t){return [t.title,t.date];})));
  var a3=tasks("下个月第一个周一交计划");
  ok(a3.length===1 && a3[0].date==="2027-01-04","3.2 时间：下个月第一个周一=2027-01-04",JSON.stringify(a3.map(function(t){return [t.title,t.date];})));
  var a4=tasks("这个月最后一个工作日交表");
  ok(a4.length===1 && a4[0].date==="2026-12-31","3.2 时间：这个月最后一个工作日=12-31",JSON.stringify(a4.map(function(t){return [t.title,t.date];})));
  var a5=tasks("元旦前完成年度总结");
  ok(a5.length===1 && a5[0].date==="2026-12-31" && a5[0].title==="完成年度总结","3.2 时间+标题：元旦前完成年度总结",JSON.stringify(a5.map(function(t){return [t.title,t.date];})));
  var hol=API.parseDate("2026年元旦",BASE).date;
  ok(hol && hol.getFullYear()===2026 && hol.getMonth()===0 && hol.getDate()===1,"3.2 时间：显式年份节日 2026年元旦");

  var b=tasks("明天上午去教务处把材料交了");
  ok(b.length===1 && b[0].title==="交材料" && b[0].place==="教务处","3.2 把字句：去教务处把材料交了→交材料/教务处",JSON.stringify(b.map(function(t){return [t.title,t.place];})));
  var b2=tasks("提前一天把材料准备好");
  ok(b2.length===1 && b2[0].title==="准备材料","3.2 把字句：提前一天把材料准备好→准备材料",JSON.stringify(b2.map(function(t){return t.title;})));
  var b3=tasks("放学前把回执单交给班主任");
  ok(b3.length===1 && b3[0].title==="交回执单" && b3[0].time==="16:30","3.2 把字句：放学前把回执单交给班主任",JSON.stringify(b3.map(function(t){return [t.title,t.time];})));
  var b4=tasks("周五前务必把回执单交给班主任");
  ok(b4.length===1 && b4[0].title==="交回执单" && b4[0].date==="2026-12-18","3.2 把字句：周五前务必把回执单交给班主任",JSON.stringify(b4.map(function(t){return [t.title,t.date];})));

  var c=tasks("明天交教案和课件");
  ok(c.length===1 && c[0].title==="交教案和课件","3.2 并列：明天交教案和课件不丢课件",JSON.stringify(c.map(function(t){return t.title;})));
  var c2=tasks("明天把教案和课件都交了");
  ok(c2.length===1 && c2[0].title==="交教案和课件","3.2 并列：把教案和课件都交了",JSON.stringify(c2.map(function(t){return t.title;})));
  var c3=tasks("明天要交教案、课件和回执单");
  ok(c3.length===1 && c3[0].title.indexOf("教案")>=0 && c3[0].title.indexOf("课件")>=0 && c3[0].title.indexOf("回执")>=0,"3.2 并列：交教案、课件和回执单",JSON.stringify(c3.map(function(t){return t.title;})));
  var c4=tasks("明天交材料，顺便把教案也交了");
  ok(c4.length===2 && has(c4.map(function(t){return t.title;}),"交教案"),"3.2 顺便+把字句：两条任务，交教案",JSON.stringify(c4.map(function(t){return t.title;})));

  var d=tasks("先开会，再改作业，最后填表");
  ok(d.length===3 && eq(d.map(function(t){return t.title;}),["开会","改作业","填表"]),"3.2 顺序切分：先开会，再改作业，最后填表",JSON.stringify(d.map(function(t){return t.title;})));

  var e=tasks("下周三开家长会，地点改到二楼会议室");
  ok(e.length===1 && e[0].title==="开家长会" && e[0].place==="二楼会议室" && e[0].date==="2026-12-23","3.2 地点调整：地点改到二楼会议室",JSON.stringify(e.map(function(t){return [t.title,t.place,t.date];})));
  var e2=tasks("下午开会，然后去接孩子");
  ok(e2.length===2 && e2[1].place==="","3.2 地点：接孩子不是地点",JSON.stringify(e2.map(function(t){return [t.title,t.place];})));
  var e3=parse("明天去不了");
  ok(e3.tasks.length===0 && e3.leftovers.length===0,"3.2 排除：明天去不了不成卡也不进未识别",JSON.stringify(e3));
  var e4=parse("如果下雨，运动会改到下周");
  ok(e4.tasks.length===0 && e4.leftovers.length===0,"3.2 排除：条件改期不成卡",JSON.stringify(e4));
  var e5=parse("时间不变，地点改到行政楼302");
  ok(e5.tasks.length===0 && e5.leftovers.length===0,"3.2 排除：时间不变+地点改到不进未识别",JSON.stringify(e5));

  var f=tasks("请于周三前提交读后感");
  ok(f.length===1 && f[0].title==="提交读后感" && f[0].date==="2026-12-16","3.2 标题：请于周三前提交读后感",JSON.stringify(f.map(function(t){return [t.title,t.date];})));
  var f2=tasks("明天记得带水杯和雨伞");
  ok(f2.length===1 && f2[0].title==="带水杯和雨伞","3.2 标题：记得带水杯和雨伞",JSON.stringify(f2.map(function(t){return t.title;})));
  var f3=tasks("明天下午三点在社区医院打疫苗，还是那里");
  ok(f3.length===1 && f3[0].title==="打疫苗" && f3[0].place==="社区医院","3.2 标题：指代补述不污染标题",JSON.stringify(f3.map(function(t){return [t.title,t.place];})));
  var f4=tasks("明天把车洗了，顺便加个油");
  ok(f4.length===2 && eq(f4.map(function(t){return t.title;}),["洗车","加油"]),"3.2 切分：洗车 + 加油两条任务",JSON.stringify(f4.map(function(t){return t.title;})));
  var f5=tasks("把明天的课调到周五");
  ok(f5.length===1 && f5[0].title==="调课" && f5[0].date==="2026-12-18","3.2 调课：把明天的课调到周五",JSON.stringify(f5.map(function(t){return [t.title,t.date];})));
  var f6=parse("周五前完成不了就算了");
  ok(f6.tasks.length===0 && f6.leftovers.length===0,"3.2 排除：完成不了就算了",JSON.stringify(f6));
})();

/* ============ 5.9 V3.6.3 通知条款降噪：一条通知只留主任务 ============ */
(function(){
  var notice="各位班主任，2026年度“夕阳情”奖学金开始申请发放了。具体要求如下：\n一、奖励对象：公办义务教育阶段学校中品学兼优或在某一方面有突出表现的家庭困难学生。\n二、奖励办法\n获奖学生每人按300元标准发放奖学金，并颁发荣誉证书。\n\n请班主任于24日-28日前，上报申请学生情况，学校将张榜公示，并利用学期结业式对获奖学生进行颁奖表彰。";
  var r=parse(notice,new Date(2026,11,24));
  ok(r.tasks.length===1,"V3.6.3 通知只生成 1 张卡（对象/办法/金额/表彰不单独成卡）",JSON.stringify(r.tasks.map(function(x){return x.title;})));
  var t=r.tasks[0]||{};
  ok(t.title==="上报申请学生情况","V3.6.3 标题剥离“请班主任于…前，”得到“上报申请学生情况”",t.title);
  ok(t.date==="2026-12-28" && t.anchor==="due" && t.category==="班务","V3.6.3 截止 12-28 / due / 班务",JSON.stringify([t.date,t.anchor,t.category]));
  ok(r.leftovers.length===0,"V3.6.3 条款说明不进入未识别片段",JSON.stringify(r.leftovers));

  var r2=parse("请各位班主任在12月28日前，提交班级名单",new Date(2026,11,24));
  ok(r2.tasks.length===1 && r2.tasks[0].date==="2026-12-28" && r2.tasks[0].title.indexOf("班主任")<0 && r2.tasks[0].title.indexOf("28")<0,
     "V3.6.3 通用祈使框架“请各位班主任在…前，”不进入标题",JSON.stringify(r2.tasks.map(function(x){return [x.title,x.date];})));

  var r3=parse("一、奖励对象：家庭困难学生\n二、奖励办法\n每人资助500元奖学金\n请班主任于28日前上报申请学生名单",new Date(2026,11,24));
  ok(r3.tasks.length===1 && r3.tasks[0].date==="2026-12-28","V3.6.3 编号条款整段降噪，仅保留上报任务",JSON.stringify(r3.tasks.map(function(x){return [x.title,x.date];})));
  ok(r3.leftovers.length===0,"V3.6.3 编号条款不进入未识别片段",JSON.stringify(r3.leftovers));

  var r4=parse("本次共评选10名获奖学生，每人资助500元",new Date(2026,11,24));
  ok(r4.tasks.length===0,"V3.6.3 评选名额/资助金额说明不成卡",JSON.stringify(r4.tasks.map(function(x){return x.title;})));
})();

/* ============ 6. 静态与版本一致性检查 ============ */
(function(){
  ok(html.indexOf('var APP_VERSION = "V4.1.0"')>=0,"APP_VERSION=V4.1.0");
  ok(html.indexOf('var ARGUS_VERSION = "4.1.0"')>=0,"ARGUS_VERSION=4.1.0");
  ok(html.indexOf('var ARGUS_MODEL_VERSION = "argus-mini-1770k"')>=0 && html.indexOf('./argus-model.js?v=1770k')>=0,"V4.1.0：模型号 argus-mini-1770k 与带版本权重地址");
  ok(/function miniLabel\(params\)\{[^}]*10000/.test(html),"V4.1.0：mini 按参数量以 10K 粒度命名（1770K）");
  var sw=fs.readFileSync(path.join(ROOT,"sw.js"),"utf8");
  ok(sw.indexOf("rige-pwa-v4-1-0")>=0,"sw.js 缓存版本升级");
  ok(html.indexOf("html.kb-open #sheet-root{position:fixed")>=0 && html.indexOf("transform:translateY(var(--vvt,0px))")>=0,"V4.0.3：键盘弹出时弹层按 visualViewport 矩形定位");
  ok(html.indexOf("vv.offsetTop||0")>=0 && html.indexOf('window.scrollTo(0,0)')<0,"V4.0.3：不再用 scrollTo 与 iOS 键盘平移对抗");
  ok(html.indexOf('height:min(95dvh,calc(100dvh - var(--kb,0px) - env(safe-area-inset-top) - 12px))')>=0,"V4.0.4：编辑页让出顶部状态栏安全区，抓手可触摸");
  ok(html.indexOf('#sheet-root .grabber,#sheet-root .shead')>=0,"V4.0.4：抓手与标题栏都可下拉关闭");
  ok(html.indexOf('var ruler="", fdays="", budget=8;')>=0 && html.indexOf('hm-fcompact')>=0,"V4.0.4：接下来较早日期完整展示、较晚日期压成一行摘要");
  // V3.6 主界面「晨光日历」：结构、字体、周次字号与双主题 token
  ok(html.indexOf(".hm-num{font-family:var(--h-serif);font-size:108px")>=0,"V3.6：衬线 108px 大日期");
  ok(html.indexOf(".hm-wk{font-size:14px")>=0,"V3.6：周次字号放大到 14px");
  ok(html.indexOf('.hm-ruler{display:grid;grid-template-columns:repeat(7,1fr)')>=0,"V3.6：七天周尺");
  ok(html.indexOf('function hmMark(t)')>=0 && html.indexOf('hm-trow')>=0 && html.indexOf('hm-fdate')>=0,"V3.6：今天条目与未来日程渲染");
  ok(html.indexOf('html[data-theme="pink"] .home{')>=0,"V3.6：浅粉主题独立 token");
  ok(html.indexOf('data-view="home"')>=0 && html.indexOf('app.className=state.view==="home"?"view-home":""')>=0,"V3.6：主页视图标记接管安全区背景");
  // V3.6.1 主页上下铺满安全区
  ok(html.indexOf('html[data-view="home"] body::before{display:none}')>=0,"V3.6.1：主页隐藏顶部白色覆盖条");
  ok(html.indexOf('html[data-view="home"] #app{padding-top:0;padding-bottom:0;background:#F8F5EC}')>=0,"V3.6.1：主页 #app 取消安全区留白并铺纸色");
  ok(html.indexOf('padding:calc(16px + env(safe-area-inset-top)) 22px calc(98px + env(safe-area-inset-bottom))')>=0,"V3.6.1：滚动区用内边距让出上下安全区");
  ok(html.indexOf('padding:16px 14px calc(16px + env(safe-area-inset-bottom))')>=0,"V3.6.1：底部纸槽按安全区上移");
  ok(html.indexOf('function syncChromeColor()')>=0 && html.indexOf('home ? (t==="pink"?"#FBF3F6":"#F8F5EC") : (t==="pink"?"#FBF3F6":"#F5F5F7")')>=0,"V3.6.1：状态栏颜色随主界面纸色同步");
  // V3.6.2 沉浸式状态栏
  ok(html.indexOf('<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">')>=0,"V3.6.2：状态栏改为 black-translucent 让纸面铺到顶");
  ok(html.indexOf('<meta name="theme-color" content="#F8F5EC">')>=0,"V3.6.2：静态 theme-color 初始为纸色");
  ok(html.indexOf('body::before{content:"";position:fixed;top:0;left:0;right:0;height:env(safe-area-inset-top);background:var(--bg)')>=0,"V3.6.2：其它页面顶部覆盖条跟随页面底色");
  var mf=JSON.parse(fs.readFileSync(path.join(ROOT,"manifest.webmanifest"),"utf8"));
  ok(mf.theme_color==="#F8F5EC" && mf.background_color==="#F8F5EC","V3.6.2：manifest 主题色与启动背景为纸色");
  ok(html.indexOf("守卫 Guard")>=0 && html.indexOf("mini 补位")>=0,"3.0 命名：守卫 Guard / mini");
  ok(/<\/html>\s*$/.test(html.trim()),"index.html 结构完整");
})();

console.log("========================================");
console.log("Argus 4.1.0 解析器测试结果： "+passed+" 通过 / "+failed+" 失败");
if(failed){
  console.log("---- 失败项 ----");
  failures.forEach(function(f,i){ console.log((i+1)+". "+f); });
  process.exit(1);
}
console.log("全部通过 ✓");
