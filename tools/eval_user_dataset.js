/* 在用户 1000 条任务句上评估 mini（task 判定 + 时间/地点/核心槽位覆盖）
 * 用法：node tools/eval_user_dataset.js [--eval-only]
 */
var fs=require('fs'),path=require('path'),vm=require('vm');
var ROOT=path.resolve(__dirname,'..');
var html=fs.readFileSync(path.join(ROOT,'index.html'),'utf8');
var b=html.match(/<script>[\s\S]*?<\/script>/g)[0].replace(/^<script>/,'').replace(/<\/script>$/,'');
var store={};
var ctx={console:console,Date:Date,Math:Math,JSON:JSON,parseInt:parseInt,parseFloat:parseFloat,isNaN:isNaN,Number:Number,String:String,Array:Array,Object:Object,RegExp:RegExp,Error:Error,Float32Array:Float32Array,Uint8Array:Uint8Array,Int8Array:Int8Array,
  localStorage:{getItem:function(k){return store[k]||null;},setItem:function(k,v){store[k]=String(v);},removeItem:function(k){delete store[k];}}};
vm.createContext(ctx);
vm.runInContext(b+";this.__api={ArgusModel:ArgusModel};",ctx);
var A=ctx.__api, M=require(path.join(ROOT,'argus-model.js'));
if(!A.ArgusModel.load(M)) throw new Error('load failed');
var rows=fs.readFileSync(path.join(__dirname,'data','user_all.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
var evalOnly=process.argv.indexOf('--eval-only')>=0;
var evalIds=evalOnly?new Set(fs.readFileSync(path.join(__dirname,'data','user_eval.jsonl'),'utf8').trim().split('\n').map(JSON.parse).map(function(x){return x.id;})):null;
function norm(s){return String(s||'').replace(/[，,。；;！!？?、：:\s]/g,'');}
function orderedTime(text,spans){
  var out=[];
  ['DATE','TIME'].forEach(function(t){
    var from=0;
    (spans[t]||[]).forEach(function(txt){
      var p=text.indexOf(txt,from); if(p<0)p=text.indexOf(txt); if(p<0)p=0;
      out.push({t:t,s:p,e:p+txt.length}); from=Math.max(from,p+txt.length);
    });
  });
  out.sort(function(a,b){return a.s-b.s;});
  return out;
}
function htmlIndex(text,sub,from){ return text.indexOf(sub,from||0); }
function randTag(text,spans){ var tags=new Array(text.length).fill('O'); Object.keys(spans).forEach(function(t){ var from=0; (spans[t]||[]).forEach(function(txt){ var p=text.indexOf(txt,from); if(p<0)p=text.indexOf(txt); if(p<0)return; from=p+txt.length; tags[p]='B-'+t; for(var i=p+1;i<p+txt.length;i++) tags[i]='I-'+t; }); }); return tags; }
var st={n:0,labelTask:0,taskProbSum:0,high:0,mid:0,timeExp:0,timeHit:0,placeExp:0,placeHit:0,coreRows:0,coreHit:0,tokOk:0,tokTot:0,per:{},tagTP:{DATE:0,TIME:0,PLACE:0,CORE:0},tagGold:{DATE:0,TIME:0,PLACE:0,CORE:0},tagPred:{DATE:0,TIME:0,PLACE:0,CORE:0}};
var bad=[];
rows.forEach(function(r){
  if(evalOnly && !evalIds.has(r.id)) return;
  st.n++;
  var m1=A.ArgusModel.predictM1(r.text), m2=A.ArgusModel.predictM2(r.text);
  var sp=m2.spans||{DATE:[],TIME:[],PLACE:[],CORE:[]};
  st.taskProbSum+=m1.pTask;
  if(m1.label==='task') st.labelTask++;
  if(m1.pTask>=0.85) st.high++;
  if(m1.pTask>=0.5) st.mid++;
  var ordered=orderedTime(r.text, sp);
  var tt=norm(ordered.map(function(x){return r.text.slice(x.s,x.e);}).join(''));
  var tr=r.meta.time_raw||'';
  var single=!(r.meta.subtasks||'').trim();
  if(tr && single){ st.timeExp++; if(tt.indexOf(norm(tr))>=0) st.timeHit++; else bad.push(['time',r.id,tr,sp.DATE.concat(sp.TIME).join('|'),r.text]); }
  var lr=r.meta.location_raw||'';
  if(lr){ st.placeExp++; if(norm(sp.PLACE.join('')).indexOf(norm(lr))>=0) st.placeHit++; else bad.push(['place',r.id,lr,sp.PLACE.join('|'),r.text]); }
  var goldCores=r.spans.filter(function(x){return x[0]==='CORE';});
  var pc=sp.CORE.join('');
  if(goldCores.length){ st.coreRows++; var okc=goldCores.some(function(g){ var s=r.text.slice(g[1],g[2]); return norm(pc).indexOf(norm(s))>=0 || norm(s).indexOf(norm(pc))>=0; }); if(okc) st.coreHit++; else bad.push(['core',r.id,goldCores.map(function(g){return r.text.slice(g[1],g[2]);}).join('|'),pc,r.text]); }
  var pt=randTag(r.text,sp);
  r.tags.forEach(function(g,i){
    st.tokTot++; if(g===pt[i]) st.tokOk++;
    ['DATE','TIME','PLACE','CORE'].forEach(function(ty){
      var gb=g.indexOf('-'+ty)>=0, pb=pt[i].indexOf('-'+ty)>=0;
      if(gb) st.tagGold[ty]++; if(pb) st.tagPred[ty]++; if(gb&&pb) st.tagTP[ty]++;
    });
  });
  var key=r.meta.time_type||'';
  if(!st.per[key]) st.per[key]={n:0,labelTask:0,high:0,timeHit:0,timeExp:0,placeHit:0,placeExp:0};
  var b2=st.per[key]; b2.n++; if(m1.label==='task')b2.labelTask++; if(m1.pTask>=0.85)b2.high++;
  if(tr && single){b2.timeExp++; if(tt.indexOf(norm(tr))>=0)b2.timeHit++;}
  if(lr){b2.placeExp++; if(norm(sp.PLACE.join('')).indexOf(norm(lr))>=0)b2.placeHit++;}
});
function pct(a,b){return b?((a/b*100).toFixed(1)+'%'):'-';}
console.log('样本',st.n,'(M1 task',pct(st.labelTask,st.n),'| >=0.85',pct(st.high,st.n),'| >=0.5',pct(st.mid,st.n),'| pTask均值',(st.taskProbSum/st.n).toFixed(3)+')');
console.log('单任务时间原文完整覆盖',st.timeHit+'/'+st.timeExp,pct(st.timeHit,st.timeExp));
console.log('地点原文完整覆盖',st.placeHit+'/'+st.placeExp,pct(st.placeHit,st.placeExp));
console.log('核心覆盖',st.coreHit+'/'+st.coreRows,pct(st.coreHit,st.coreRows));
console.log('逐字标签一致',st.tokOk+'/'+st.tokTot,pct(st.tokOk,st.tokTot));
['DATE','TIME','PLACE','CORE'].forEach(function(ty){var tp=st.tagTP[ty],pr=tp/st.tagPred[ty]||0,rc=tp/st.tagGold[ty]||0,f=pr+rc?2*pr*rc/(pr+rc):0;console.log('  '+ty+' 逐字 F1',(f*100).toFixed(1)+'%','P',(pr*100).toFixed(1)+'%','R',(rc*100).toFixed(1)+'%');});
Object.keys(st.per).sort().forEach(function(k){var x=st.per[k];console.log(' ',k,x.n,'M1task',pct(x.labelTask,x.n),'>=.85',pct(x.high,x.n),'time',pct(x.timeHit,x.timeExp),'place',pct(x.placeHit,x.placeExp));});
console.log('失败样本（前 20）：');
bad.slice(0,20).forEach(function(x){console.log(' ',x[0],x[1],'期望:',x[2],'实际:',x[3],'|',x[4]);});
