/* 小模型野生样例对照（手工构造的日常/通知/碎片/口语句，非训练集）：
 * node tools/eval_wild.js [model.js]  → 打印 M1 判定准确率与补位过滤结果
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
vm.runInContext(parserSrc+";this.__api={ArgusModel:ArgusModel,argusAssistFilter:argusAssistFilter};",ctx);
var A=ctx.__api;
var mp=process.argv[2]?path.resolve(process.argv[2]):path.join(ROOT,"argus-model.js");
if(!A.ArgusModel.load(require(mp))) throw new Error("load fail");
var TASKS=["周四完成学习通网上教研","下周四完成社团学习评价表","明天吃一顿费大厨","去洗车","去学滑雪","元旦去泡温泉","周末带娃去动物园","下周三给车做保养","记得给猫驱虫","帮邻居收个快递","去楼下取个快递","明早出门前把垃圾倒了","把窗帘拆下来洗了","给爸妈订个生日蛋糕","周五下午去剪头发","月底前把保险续了","晚上去药店买点感冒药","后天上午带孩子去打疫苗","明天记得交电费","帮我把旧手机照片导出来","周末去把车洗了","去银行换点现金","今晚把明天要带的材料准备好","明天下雨，记得带伞","周五前把报销单交给财务","孩子明天要交手工作业，今晚做完","下午去学校接孩子，顺便买菜"];
var NEG=["时长约10分钟","数学组有主题式教研案例展示交流环节","我等你消息给我打电话就行","哈哈哈宝宝今天会翻身了，太可爱了","找到了，在妈妈包里","根据学校规定，教案每月检查一次","按照学校教学常规，教案每月抽查一次，具体时间另行通知","春游接龙开始：1.张老师 2.李老师 3.王老师，想去的接上","恭喜李老师获市教学能手，大家鼓掌","我是教导处小李","后勤处","李老师","周五食堂有包子，别错过","今日午餐新增红烧肉、清炒时蔬和紫菜蛋汤","转发一下上周五的监考安排，大家核对下有没有漏","明天下午的数学教研改到下周了，具体时间等通知","我校定于9月21日晚上7:30召开家长座谈会，地点：四楼多媒体室","请各院系于6月22日前将相关材料报送至学生工作部办公室，电子版发送至邮箱xsc@llu.edu.cn","孩子发烧了，今天先请假","昨天下午已经把教案交上去了","如果下雨就不去了","要不要买点水果","这周末玩得真开心","今天天气真不错","孩子咳嗽好几天了","培训取消了","会议改到下午三点","各位老师下午好","收到请回复","请相互转告","详情见群通知","你们家装修得真好看","今天加班到很晚","快递还没到","学校门口在修路","这花真漂亮","谢谢配合"];
function evalSet(arr, wantTask){ var ok=0, wrong=[]; arr.forEach(function(t){ var r=A.ArgusModel.predictM1(t); var isTask=r.label==="task"; var good=isTask===wantTask; if(good) ok++; else wrong.push([r.pTask, t, r.label]); }); return {ok:ok,total:arr.length,wrong:wrong}; }
var a=evalSet(TASKS,true), b=evalSet(NEG,false);
console.log("MODEL", A.ArgusModel.info().version, "params", A.ArgusModel.info().params);
console.log("TASKS recall",a.ok+"/"+a.total,"missed:",a.wrong.map(function(w){return w[1]+"("+Math.round(w[0]*100)+"%)";}).join(" | "));
console.log("NEG specificity",b.ok+"/"+b.total,"false task:",b.wrong.map(function(w){return w[1]+"("+Math.round(w[0]*100)+"%)";}).join(" | "));
var passed=[]; TASKS.concat(NEG).forEach(function(t){ var m1=A.ArgusModel.predictM1(t),m2=A.ArgusModel.predictM2(t); var f=A.argusAssistFilter(t,m1,m2); if(f) passed.push([t,f.title]); });
console.log("assistFilter passed",passed.length,":",passed.map(function(p){return p[0]+"=>"+p[1];}).join(" | "));
