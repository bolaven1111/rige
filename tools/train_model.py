# -*- coding: utf-8 -*-
"""训练/评估/量化导出 阿耳戈斯端侧小模型 argus-mini。
M1：字符级小卷积网络，分句意图 8 类。
M2：字符级小卷积网络，逐字 BIO 槽位（DATE/TIME/PLACE/CORE）。
训练数据：合成语料（按句式家族切分）+ 七套语料规则教师弱标签（仅训练集，留出 suite5 与合成测试集评估）。
运行：python3 tools/train_model.py
产物：tools/model_raw.npz、tools/model_metrics.json、tools/model_fixtures.json
"""
import json, os, math, time, random, copy, re, argparse
from collections import Counter
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
LABELS = ["task","chat","past","question","discuss","hypothesis","negation","info"]
TAGS = ["O","B-DATE","I-DATE","B-TIME","I-TIME","B-PLACE","I-PLACE","B-CORE","I-CORE"]
EMB_ROWS = 2048
PROFILES = {
    # 11 万参数基线规模（新数据重训）
    "small": {"version":"argus-mini-0.3","dim1":24,"ch1":48,"fc1":64,"dim2":16,"ch2":48,"drop":0.15,"ls":0.03,"wd":3e-4,"epochs1":10,"epochs2":10},
    # 约 39 万参数（30-50 万目标）
    "large": {"version":"argus-mini-0.3","dim1":48,"ch1":144,"fc1":176,"dim2":36,"ch2":144,"drop":0.30,"ls":0.03,"wd":3e-4,"epochs1":14,"epochs2":12},
}
CFG = dict(PROFILES["small"])
SEED = 20261215
torch.manual_seed(SEED); np.random.seed(SEED); random.seed(SEED)

def fnv_ids(text, mod):
    out=[]
    for ch in text:
        h=2166136261
        h ^= ord(ch); h = (h*16777619) & 0xffffffff
        out.append(h % mod)
    return out

class M1(nn.Module):
    def __init__(self):
        super().__init__()
        dim1,ch1,fc1=CFG["dim1"],CFG["ch1"],CFG["fc1"]
        self.emb=nn.Embedding(EMB_ROWS,dim1)
        self.convs=nn.ModuleList([nn.Conv1d(dim1,ch1,k,padding=k//2) for k in (1,3,5)])
        self.fc1=nn.Linear(ch1*3,fc1); self.drop=nn.Dropout(CFG.get("drop",0.0)); self.fc2=nn.Linear(fc1,len(LABELS))
    def forward(self, idx, mask):
        T=idx.shape[1]
        e=self.emb(idx).transpose(1,2)
        e=e*mask[:,None,:].to(e.dtype)   # 关键：padding 位清零，避免污染句尾卷积
        outs=[]
        for c in self.convs:
            h=F.relu(c(e))[:,:,:T]
            h=h.masked_fill(~mask[:,None,:], -1e4)
            outs.append(h.max(dim=2).values)
        z=self.drop(F.relu(self.fc1(torch.cat(outs,1))))
        return self.fc2(z)

class M2(nn.Module):
    def __init__(self):
        super().__init__()
        dim2,ch2=CFG["dim2"],CFG["ch2"]
        self.emb=nn.Embedding(EMB_ROWS,dim2)
        self.c1=nn.Conv1d(dim2,ch2,3,padding=1)
        self.c2=nn.Conv1d(ch2,ch2,3,padding=2,dilation=2)
        self.fc=nn.Linear(ch2,len(TAGS))
    def forward(self, idx, mask=None):
        e=self.emb(idx).transpose(1,2)
        if mask is not None: e=e*mask[:,None,:].to(e.dtype)
        h=F.relu(self.c1(e)); h=F.relu(self.c2(h))
        return self.fc(h.transpose(1,2))

def load_split(split):
    rows=[]
    with open(os.path.join(DATA,split+".jsonl"),encoding="utf-8") as f:
        for line in f:
            x=json.loads(line); x["ids"]=fnv_ids(x["text"],EMB_ROWS); rows.append(x)
    return rows

def load_corpus():
    rows=[]
    p=os.path.join(DATA,"corpus_clauses.jsonl")
    if not os.path.exists(p): return rows
    with open(p,encoding="utf-8") as f:
        for line in f:
            x=json.loads(line); x["ids"]=fnv_ids(x["text"],EMB_ROWS); rows.append(x)
    return rows

def batch_m1(rows, idxs):
    xs=[rows[i] for i in idxs]
    T=max(len(x["ids"]) for x in xs)
    ii=torch.zeros(len(xs),T,dtype=torch.long); mk=torch.zeros(len(xs),T,dtype=torch.bool)
    yy=torch.empty(len(xs),dtype=torch.long)
    for k,x in enumerate(xs):
        L=len(x["ids"]); ii[k,:L]=torch.tensor(x["ids"]); mk[k,:L]=True; yy[k]=LABELS.index(x["label"])
    return ii,mk,yy,xs

def train_m1(tr,va,epochs=12):
    model=M1(); opt=torch.optim.Adam(model.parameters(),lr=3e-3,weight_decay=CFG.get("wd",1e-4))
    cnt=Counter(x["label"] for x in tr)
    w=torch.tensor([(len(tr)/(len(LABELS)*cnt[l]))**0.5 for l in LABELS],dtype=torch.float)
    rng=random.Random(1); best=-1; best_state=None
    for ep in range(epochs):
        model.train(); idx=list(range(len(tr))); rng.shuffle(idx); loss_sum=0; nb=0
        for s in range(0,len(idx),128):
            ii,mk,yy,xs=batch_m1(tr,idx[s:s+128])
            logits=model(ii,mk); loss=F.cross_entropy(logits,yy,weight=w,label_smoothing=CFG.get("ls",0.0))
            opt.zero_grad(); loss.backward(); opt.step(); loss_sum+=loss.item(); nb+=1
        acc,_,_=eval_m1(model,va)
        print("M1 ep%d loss %.3f val_acc %.4f"%(ep+1,loss_sum/nb,acc))
        if acc>best: best=acc; best_state=copy.deepcopy(model.state_dict())
    if best_state is not None: model.load_state_dict(best_state)
    return model

@torch.no_grad()
def m1_preds(model,rows,bs=256):
    model.eval(); preds=[]; probs=[]
    for s in range(0,len(rows),bs):
        ii,mk,yy,xs=batch_m1(rows,list(range(s,min(s+bs,len(rows)))))
        p=F.softmax(model(ii,mk),1); probs.append(p.numpy()); preds+=p.argmax(1).tolist()
    return preds,np.vstack(probs)

def macro_f1(preds,gold,n=len(LABELS)):
    f1s=[]
    for c in range(n):
        tp=sum(1 for a,b in zip(preds,gold) if a==c and b==c)
        fp=sum(1 for a,b in zip(preds,gold) if a==c and b!=c)
        fn=sum(1 for a,b in zip(preds,gold) if a!=c and b==c)
        pre=tp/(tp+fp) if tp+fp else 0; rec=tp/(tp+fn) if tp+fn else 0
        f1s.append(round(2*pre*rec/(pre+rec),4) if pre+rec else 0.0)
    return f1s

def eval_m1(model,rows):
    preds,probs=m1_preds(model,rows)
    gold=[LABELS.index(x["label"]) for x in rows]
    acc=sum(int(a==b) for a,b in zip(preds,gold))/len(gold)
    f1s=macro_f1(preds,gold)
    return acc,sum(f1s)/len(f1s),f1s

def train_m2(tr,va,epochs=10):
    model=M2(); opt=torch.optim.Adam(model.parameters(),lr=3e-3,weight_decay=CFG.get("wd",1e-4))
    tagc=Counter(t for x in tr for t in x["tags"])
    w=torch.tensor([(sum(tagc.values())/(len(TAGS)*tagc[t]))**0.7 if tagc[t] else 1.0 for t in TAGS],dtype=torch.float)
    w[0]=0.35
    rng=random.Random(2); best=-1; best_state=None
    for ep in range(epochs):
        model.train(); idx=list(range(len(tr))); rng.shuffle(idx); loss_sum=0; nb=0
        for s in range(0,len(idx),128):
            xs=[tr[i] for i in idx[s:s+128]]
            T=max(len(x["ids"]) for x in xs)
            ii=torch.zeros(len(xs),T,dtype=torch.long); tags=torch.full((len(xs),T),-100,dtype=torch.long)
            mk=torch.zeros(len(xs),T,dtype=torch.bool)
            for k,x in enumerate(xs):
                L=len(x["ids"]); ii[k,:L]=torch.tensor(x["ids"]); mk[k,:L]=True; tags[k,:L]=torch.tensor([TAGS.index(t) for t in x["tags"]])
            logits=model(ii,mk); loss=F.cross_entropy(logits.reshape(-1,len(TAGS)),tags.reshape(-1),weight=w,ignore_index=-100)
            opt.zero_grad(); loss.backward(); opt.step(); loss_sum+=loss.item(); nb+=1
        f1,acc=eval_m2(model,va)
        print("M2 ep%d loss %.3f val_tok_acc %.4f val_span_f1 %.4f"%(ep+1,loss_sum/nb,acc,f1))
        if f1>best: best=f1; best_state=copy.deepcopy(model.state_dict())
    if best_state is not None: model.load_state_dict(best_state)
    return model

def viterbi(logits):
    """logits [T, C]；硬约束 BIO 合法路径，返回标签下标列表。"""
    T,C=len(logits),len(logits[0])
    NEG=-1e30
    def ok(p,c):
        if c==0 or TAGS[c].startswith("B-"): return True
        if TAGS[c].startswith("I-"):
            x=TAGS[c][2:]; return TAGS[p] in ("B-"+x,"I-"+x)
        return False
    dp=[[NEG]*C for _ in range(T)]; bk=[[0]*C for _ in range(T)]
    for c in range(C): dp[0][c]=logits[0][c]
    for t in range(1,T):
        for c in range(C):
            best=NEG; arg=0
            for p in range(C):
                if not ok(p,c): continue
                v=dp[t-1][p]
                if v>best: best=v; arg=p
            dp[t][c]=best+logits[t][c]; bk[t][c]=arg
    cur=max(range(C),key=lambda c:dp[T-1][c]); out=[cur]
    for t in range(T-1,0,-1):
        cur=bk[t][cur]; out.append(cur)
    return out[::-1]

def spans_from_tags(tags):
    spans=[]; cur=None
    for i,t in enumerate(tags):
        if t.startswith("B-"):
            if cur: spans.append(cur)
            cur=[t[2:],i,i+1]
        elif t.startswith("I-") and cur and cur[0]==t[2:]:
            cur[2]=i+1
        else:
            if cur: spans.append(cur); cur=None
    if cur: spans.append(cur)
    return spans

def span_metrics(gold_rows,pred_tags):
    tp=fp=fn=0
    for x,pt in zip(gold_rows,pred_tags):
        g=set(tuple(s) for s in spans_from_tags(x["tags"]))
        p=set(tuple(s) for s in spans_from_tags(pt))
        tp+=len(g&p); fp+=len(p-g); fn+=len(g-p)
    pre=tp/(tp+fp) if tp+fp else 0; rec=tp/(tp+fn) if tp+fn else 0
    return (2*pre*rec/(pre+rec) if pre+rec else 0), pre, rec

@torch.no_grad()
def m2_preds(model,rows,bs=256):
    model.eval(); out=[]
    for s in range(0,len(rows),bs):
        xs=rows[s:s+bs]; T=max(len(x["ids"]) for x in xs)
        ii=torch.zeros(len(xs),T,dtype=torch.long); mk=torch.zeros(len(xs),T,dtype=torch.bool)
        for k,x in enumerate(xs): ii[k,:len(x["ids"])]=torch.tensor(x["ids"]); mk[k,:len(x["ids"])]=True
        logits=model(ii,mk).numpy()
        for k,x in enumerate(xs):
            L=len(x["ids"]); ids=viterbi(logits[k,:L].tolist())
            out.append([TAGS[j] for j in ids])
    return out

def eval_m2(model,rows):
    preds=m2_preds(model,rows)
    f1,_,_=span_metrics(rows,preds)
    correct=tot=0
    for x,pt in zip(rows,preds):
        tot+=len(x["tags"]); correct+=sum(int(a==b) for a,b in zip(x["tags"],pt))
    return f1, correct/tot

# ---------- 量化：按行（输出通道/词行）对称 int8 ----------
def qrows(mat):
    a=np.asarray(mat,dtype=np.float32)
    R=a.shape[0]; flat=a.reshape(R,-1)
    scales=(np.abs(flat).max(axis=1)/127.0)
    scales=np.where(scales>0,scales,1.0).astype(np.float32)
    q=np.clip(np.round(flat/scales[:,None]),-127,127).astype(np.int8).reshape(a.shape)
    return q, scales

def dqrows(q,scales):
    q=np.asarray(q); s=np.asarray(scales,dtype=np.float32)
    return q.astype(np.float32)*s.reshape((-1,)+ (1,)*(q.ndim-1))

def b64(q):
    import base64
    return base64.b64encode(np.asarray(q,dtype=np.int8).tobytes()).decode("ascii")

def main():
    global CFG
    ap=argparse.ArgumentParser()
    ap.add_argument("--profile",choices=list(PROFILES.keys()),default="small")
    ap.add_argument("--drop",type=float,default=None)
    ap.add_argument("--ls",type=float,default=None)
    ap.add_argument("--wd",type=float,default=None)
    ap.add_argument("--epochs1",type=int,default=None)
    ap.add_argument("--epochs2",type=int,default=None)
    args=ap.parse_args()
    CFG=dict(PROFILES[args.profile])
    for k in ("drop","ls","wd","epochs1","epochs2"):
        if getattr(args,k) is not None: CFG[k]=getattr(args,k)
    print("PROFILE",args.profile,CFG)
    t0=time.time()
    tr=load_split("train"); va=load_split("val"); te=load_split("test")
    corpus=load_corpus(); corpus_tr=[x for x in corpus if x.get("suite")!=5]; c5=[x for x in corpus if x.get("suite")==5]
    rng0=random.Random(9)
    # 语料任务正例只取规则明确命中(legacy/open)且像正常句子的，抽样 500 条，避免通知碎片污染 task 先验
    def clean_task_clause(x):
        t=x["text"]
        if re.search(r"[【】@：:；;]", t): return False
        if re.match(r"^(?:时间|地点|内容|主题|参会人员|备注|地址|电话|对象|范围)\s", t): return False
        if len(t)<=8 and ("地点" in t or "召开" in t): return False
        return len(t)<=30
    c_task=[x for x in corpus_tr if x["label"]=="task" and x.get("src") in ("legacy","open") and clean_task_clause(x)]
    # 真实负例：规则未判任务的分句（通知/接龙/制度/称谓/碎片）加入训练；
    # 但短小、带动作词且没有“通知/过去/邀请”等非任务标记的分句可能是规则漏掉的个人任务
    # （如“去洗车”“元旦去泡温泉”“带上行驶证”），不能当负例喂给模型，直接剔除。
    def keep_corpus_negative(x):
        t=x["text"]
        if not (2<=len(t)<=45): return False
        if len(t)<=18 and re.search(r"[去买取交还洗做带拿送把将寄修换查写订约领填]", t):
            if re.search(r"(可以|大家|试试|尝尝|接上|接后面|了|吗|？|谢谢|感谢|通知|接龙|群里|群文件|邮箱|@|会议|活动|培训|教研|学校|老师|家长|学生|班级|回复|请知悉|另行|已|制度|规定|要求|安排|名单|统计|上报|报送|转发)", t):
                return True
            return False
        return True
    c_other=[x for x in corpus_tr if x["label"]!="task" and keep_corpus_negative(x)]
    c_pick=rng0.sample(c_task,min(500,len(c_task)))+c_other
    tr_all=tr+c_pick
    print("data synthetic",len(tr),"corpus_task",min(500,len(c_task)),"corpus_neg",len(c_other),"corpus_added",len(c_pick),"val",len(va),"test",len(te),"c5",len(c5))

    m1=train_m1(tr_all,va,epochs=CFG.get("epochs1",10))
    acc,mf1,f1s=eval_m1(m1,te)
    print("M1 TEST acc %.4f macroF1 %.4f"%(acc,mf1),dict(zip(LABELS,f1s)))
    # suite5 外部一致性（未参与训练的真实通知分句；口径：是否任务）
    p5,_=m1_preds(m1,c5)
    g5=[0 if x["label"]=="task" else 1 for x in c5]
    a5=sum(int((0 if p==0 else 1)==g) for p,g in zip(p5,g5))/len(g5)
    print("M1 corpus5(task/non-task) agreement %.4f"%(1-a5) if False else "M1 corpus5 task-agree %.4f"%a5)

    m2=train_m2(tr,va,epochs=CFG.get("epochs2",10))
    sf1,tacc=eval_m2(m2,te)
    print("M2 TEST spanF1 %.4f tokAcc %.4f"%(sf1,tacc))

    torch.save({"m1":m1.state_dict(),"m2":m2.state_dict()}, os.path.join(HERE,"model_state.pt"))
    # ---- 量化（按行） ----
    q={}
    q["m1_emb"]=qrows(m1.emb.weight.detach().numpy())
    q["m1_convs"]=[]
    for c in m1.convs:
        qw,sw=qrows(c.weight.detach().numpy()); qb,sb=qrows(c.bias.detach().numpy().reshape(-1,1))
        q["m1_convs"].append((c.kernel_size[0],qw,sw,qb.reshape(-1),sb))
    def qlin(lin):
        qw,sw=qrows(lin.weight.detach().numpy()); qb,sb=qrows(lin.bias.detach().numpy().reshape(-1,1))
        return qw,sw,qb.reshape(-1),sb
    q["m1_fc1"]=qlin(m1.fc1); q["m1_fc2"]=qlin(m1.fc2)
    q["m2_emb"]=qrows(m2.emb.weight.detach().numpy())
    q["m2_c1"]=(qlin(m2.c1),1); q["m2_c2"]=(qlin(m2.c2),2); q["m2_fc"]=qlin(m2.fc)

    # numpy 前向（复刻 JS），用于量化后指标与 fixture
    def m1_np(text):
        ids=fnv_ids(text,EMB_ROWS); T=len(ids)
        E=dqrows(*q["m1_emb"])
        x=E[np.array(ids)].T
        outs=[]
        for k,qw,sw,qb,sb in q["m1_convs"]:
            w=dqrows(qw,sw); b=qb*sb
            pad=k//2; xp=np.pad(x,((0,0),(pad,pad)))
            O=w.shape[0]; y=np.zeros((O,T),dtype=np.float32)
            for t in range(T):
                y[:,t]=np.maximum(0, np.tensordot(w, xp[:,t:t+k], axes=([1,2],[0,1]))+b)
            outs.append(y.max(1))
        z=np.concatenate(outs)
        w1,s1,b1,sb1=q["m1_fc1"]; z=np.maximum(0, (dqrows(w1,s1)@z) + b1*sb1)
        w2,s2,b2,sb2=q["m1_fc2"]; logits=(dqrows(w2,s2)@z)+b2*sb2
        e_=np.exp(logits-logits.max()); return e_/e_.sum()
    def conv_np(x, lin, dil, k=3):
        w,sw,qb,sb=lin; w=dqrows(w,sw); b=qb*sb
        pad=dil; xp=np.pad(x,((0,0),(pad,pad))); O=w.shape[0]; T=x.shape[1]
        y=np.zeros((O,T),dtype=np.float32)
        for t in range(T):
            cols=np.stack([xp[:,t+dil*j] for j in range(k)],axis=1)
            y[:,t]=np.maximum(0, np.tensordot(w,cols,axes=([1,2],[0,1]))+b)
        return y
    def m2_np(text):
        ids=fnv_ids(text,EMB_ROWS); T=len(ids)
        x=dqrows(*q["m2_emb"])[np.array(ids)].T
        h=conv_np(x,q["m2_c1"][0],1)
        h=conv_np(h,q["m2_c2"][0],2)
        w,sw,qb,sb=q["m2_fc"]; logits=(dqrows(w,sw)@h).T + qb*sb
        return logits
    te_preds=[]; gold=[LABELS.index(x["label"]) for x in te]
    for x in te:
        p=m1_np(x["text"]); te_preds.append(int(p.argmax()))
    qacc=sum(int(a==b) for a,b in zip(te_preds,gold))/len(gold)
    qf1=macro_f1(te_preds,gold)
    pred_tags=[]
    for x in te:
        lg=m2_np(x["text"]).tolist()
        ids=viterbi(lg); pred_tags.append([TAGS[i] for i in ids])
    qsf1,qpre,qrec=span_metrics(te,pred_tags)
    qtok=sum(sum(int(a==b) for a,b in zip(x["tags"],pt)) for x,pt in zip(te,pred_tags))/sum(len(x["tags"]) for x in te)
    c5m2=[x for x in c5 if x.get("tags")]
    c5_pred=[]
    for x in c5m2:
        lg=m2_np(x["text"]).tolist(); ids=viterbi(lg); c5_pred.append([TAGS[i] for i in ids])
    c5_f1=T.span_metrics(c5m2,c5_pred)[0] if False else span_metrics(c5m2,c5_pred)[0]
    print("QUANT M1 acc %.4f macroF1 %.4f | M2 spanF1 %.4f tokAcc %.4f | M2 corpus5 pseudo spanF1 %.4f"%(qacc,sum(qf1)/len(qf1),qsf1,qtok,c5_f1))
    # 量化后 suite5 一致性
    p5q=[int(m1_np(x["text"]).argmax()) for x in c5]
    a5q=sum(int((0 if p==0 else 1)==(0 if x["label"]=="task" else 1)) for p,x in zip(p5q,c5))/len(c5)

    fixtures=[]
    rng=random.Random(5); idxs=rng.sample(range(len(te)),min(60,len(te)))
    for i in idxs:
        x=te[i]; p=m1_np(x["text"]); lg=m2_np(x["text"]).tolist(); ids=viterbi(lg)
        fixtures.append({"text":x["text"],"label":x["label"],"expLabel":LABELS[int(p.argmax())],
                         "probs":[round(float(v),6) for v in p],
                         "expTags":[TAGS[j] for j in ids],"goldTags":x["tags"]})
    json.dump(fixtures,open(os.path.join(HERE,"model_fixtures.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)

    # npz 保存（按行量化）
    arr={}
    def put(nm,q,s): arr[nm+"_q"]=q; arr[nm+"_s"]=s
    put("m1_emb",*q["m1_emb"])
    for i,(k,qw,sw,qb,sb) in enumerate(q["m1_convs"]):
        put("m1_c%d"%i,qw,sw); put("m1_cb%d"%i,qb,sb)
    put("m1_fc1",*q["m1_fc1"][:2]); put("m1_fc1b",q["m1_fc1"][2],q["m1_fc1"][3])
    put("m1_fc2",*q["m1_fc2"][:2]); put("m1_fc2b",q["m1_fc2"][2],q["m1_fc2"][3])
    put("m2_emb",*q["m2_emb"])
    for nm,key in (("m2_c1","m2_c1"),("m2_c2","m2_c2"),("m2_fc","m2_fc")):
        lin=q[key][0] if isinstance(q[key],tuple) and isinstance(q[key][0],tuple) else q[key]
        put(nm,lin[0],lin[1]); put(nm+"b",lin[2],lin[3])
    np.savez(os.path.join(HERE,"model_raw.npz"),**arr)

    total_params=int(sum(a.size for k,a in arr.items() if k.endswith("_q")))
    metrics={
      "model":CFG["version"],"profile":args.profile,"config":CFG,"seed":SEED,"time":time.strftime("%Y-%m-%d %H:%M:%S"),
      "data":{"synthetic_train":len(tr),"corpus_task":min(500,len(c_task)),"corpus_neg":len(c_other),"corpus_added":len(c_pick),"val":len(va),"test":len(te),"corpus5_eval":len(c5)},
      "m1":{"synthetic_test_acc":round(qacc,4),"synthetic_test_macro_f1":round(sum(qf1)/len(qf1),4),
            "per_class_f1":dict(zip(LABELS,qf1)),
            "corpus5_task_agreement":round(a5q,4),"quantized":True},
      "m2":{"synthetic_test_span_f1":round(qsf1,4),"span_precision":round(qpre,4),"span_recall":round(qrec,4),
            "token_acc":round(qtok,4),"quantized":True},
      "params":total_params,
      "quant_bytes":int(sum(a.tobytes().__len__() for k,a in arr.items() if k.endswith("_q"))),
      "fixtures":len(fixtures)
    }
    json.dump(metrics,open(os.path.join(HERE,"model_metrics.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    print("params",total_params,"elapsed %.1fs"%(time.time()-t0))
    print(json.dumps(metrics,ensure_ascii=False,indent=1))

if __name__=="__main__":
    main()
