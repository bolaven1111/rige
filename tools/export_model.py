# -*- coding: utf-8 -*-
"""把 tools/model_raw.npz 量化权重导出为纯 JS 权重文件 argus-model.js。
运行：python3 tools/export_model.py
"""
import os, json, base64, time
import numpy as np

HERE=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(HERE)
z=np.load(os.path.join(HERE,"model_raw.npz"))
metrics=json.load(open(os.path.join(HERE,"model_metrics.json"),encoding="utf-8"))

def tensor(qk, sk):
    q=z[qk]; s=z[sk]
    return {"shape":[int(x) for x in q.shape],
            "s":[round(float(x),8) for x in np.asarray(s).reshape(-1)],
            "q":base64.b64encode(q.astype(np.int8).tobytes()).decode("ascii")}

def bias(bq, bs):
    q=z[bq].astype(np.float32); s=z[bs].astype(np.float32)
    return [round(float(x),6) for x in (q*s).reshape(-1)]

model={
 "v":"argus-mini-0.1",
 "built":time.strftime("%Y-%m-%d"),
 "params":int(metrics["params"]),
 "qbytes":int(metrics["quant_bytes"]),
 "labels":["task","chat","past","question","discuss","hypothesis","negation","info"],
 "tags":["O","B-DATE","I-DATE","B-TIME","I-TIME","B-PLACE","I-PLACE","B-CORE","I-CORE"],
 "m1":{
   "emb":tensor("m1_emb_q","m1_emb_s"),
   "convs":[
     {"k":1,"in":24,"out":48,"w":tensor("m1_c0_q","m1_c0_s"),"b":bias("m1_cb0_q","m1_cb0_s")},
     {"k":3,"in":24,"out":48,"w":tensor("m1_c1_q","m1_c1_s"),"b":bias("m1_cb1_q","m1_cb1_s")},
     {"k":5,"in":24,"out":48,"w":tensor("m1_c2_q","m1_c2_s"),"b":bias("m1_cb2_q","m1_cb2_s")}
   ],
   "fc1":{"in":144,"out":64,"w":tensor("m1_fc1_q","m1_fc1_s"),"b":bias("m1_fc1b_q","m1_fc1b_s")},
   "fc2":{"in":64,"out":8,"w":tensor("m1_fc2_q","m1_fc2_s"),"b":bias("m1_fc2b_q","m1_fc2b_s")}
 },
 "m2":{
   "emb":tensor("m2_emb_q","m2_emb_s"),
   "c1":{"k":3,"dil":1,"in":16,"out":48,"w":tensor("m2_c1_q","m2_c1_s"),"b":bias("m2_c1b_q","m2_c1b_s")},
   "c2":{"k":3,"dil":2,"in":48,"out":48,"w":tensor("m2_c2_q","m2_c2_s"),"b":bias("m2_c2b_q","m2_c2b_s")},
   "fc":{"in":48,"out":9,"w":tensor("m2_fc_q","m2_fc_s"),"b":bias("m2_fcb_q","m2_fcb_s")}
 }
}
js=("/* 日格 PWA · 阿耳戈斯端侧小模型权重（argus-mini-0.1）\n"
    " * 由 tools/train_model.py + tools/export_model.py 自动生成，请勿手改。\n"
    " * M1：字符级小卷积网络，分句意图 8 类（task/chat/past/question/discuss/hypothesis/negation/info）\n"
    " * M2：字符级小卷积网络，逐字 BIO 槽位（DATE/TIME/PLACE/CORE）\n"
    " * 影子模式：只记录与规则的分歧，不改变界面识别结果；推理纯本地，不联网、不上传。\n"
    " * 参数量："+str(metrics["params"])+"；int8 量化："+str(metrics["quant_bytes"])+" 字节。\n"
    " */\n"
    "(function (g) {\n"
    "  var M = "+json.dumps(model,ensure_ascii=False,separators=(",",":"))+";\n"
    "  if (typeof module !== \"undefined\" && module.exports) module.exports = M;\n"
    "  if (g) g.RIGE_ARGUS_MODEL = M;\n"
    "})(typeof window !== \"undefined\" ? window : null);\n")
out=os.path.join(ROOT,"argus-model.js")
open(out,"w",encoding="utf-8").write(js)
print("wrote",out,len(js.encode("utf-8")),"bytes")
m=metrics
print("M1 acc",m["m1"]["synthetic_test_acc"],"macroF1",m["m1"]["synthetic_test_macro_f1"],"c5 agree",m["m1"]["corpus5_task_agreement"])
print("M2 spanF1",m["m2"]["synthetic_test_span_f1"],"tokAcc",m["m2"]["token_acc"])
