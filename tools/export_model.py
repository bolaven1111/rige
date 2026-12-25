# -*- coding: utf-8 -*-
"""把 tools/model_raw.npz 量化权重导出为纯 JS 权重文件 argus-model.js。
支持 0.4 新结构：显式字符词表 + M1 max/mean 池化 + M2 多层空洞卷积残差。
运行：python3 tools/export_model.py
"""
import os, json, base64, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
z = np.load(os.path.join(HERE, "model_raw.npz"))
metrics = json.load(open(os.path.join(HERE, "model_metrics.json"), encoding="utf-8"))
arch = metrics.get("arch", {})


def tensor(qk, sk):
    q = z[qk]
    s = z[sk]
    return {"shape": [int(x) for x in q.shape],
            "s": [round(float(x), 8) for x in np.asarray(s).reshape(-1)],
            "q": base64.b64encode(q.astype(np.int8).tobytes()).decode("ascii")}


def bias(bq, bs):
    q = z[bq].astype(np.float32)
    s = z[bs].astype(np.float32)
    return [round(float(x), 6) for x in (q * s).reshape(-1)]


def conv_block(prefix, bprefix, k, dil=None, force_out=None, force_in=None):
    wq = z[prefix + "_q"]
    shape = wq.shape
    d = {"k": k, "in": int(shape[1]), "out": int(shape[0]),
         "w": tensor(prefix + "_q", prefix + "_s"), "b": bias(bprefix + "_q", bprefix + "_s")}
    if dil is not None:
        d["dil"] = dil
    return d


def fc_block(prefix):
    wq = z[prefix + "_q"]
    shape = wq.shape
    return {"in": int(shape[1]), "out": int(shape[0]),
            "w": tensor(prefix + "_q", prefix + "_s"), "b": bias(prefix + "b_q", prefix + "b_s")}


m1_convs = []
for i, (k, ch) in enumerate(arch.get("m1_convs", [[1, 0], [3, 0], [5, 0]])):
    m1_convs.append(conv_block("m1_c%d" % i, "m1_cb%d" % i, k))
m2_convs = []
for i, (k, dil) in enumerate(arch.get("m2_convs", [[3, 1], [3, 2]])):
    m2_convs.append(conv_block("m2_c%d" % (i + 1), "m2_c%db" % (i + 1), k, dil=dil))

model = {
    "v": metrics.get("model", "argus-mini-1090k"),
    "built": time.strftime("%Y-%m-%d"),
    "params": int(metrics["params"]),
    "qbytes": int(metrics["quant_bytes"]),
    "vocab": metrics.get("vocab", ""),
    "unk_rows": int(metrics.get("unk_rows", 128)),
    "labels": ["task", "chat", "past", "question", "discuss", "hypothesis", "negation", "info"],
    "tags": ["O", "B-DATE", "I-DATE", "B-TIME", "I-TIME", "B-PLACE", "I-PLACE", "B-CORE", "I-CORE"],
    "m1": {
        "emb": tensor("m1_emb_q", "m1_emb_s"),
        "convs": m1_convs,
        "pool": arch.get("m1_pool", "max"),
        "fc1": fc_block("m1_fc1"),
        "fc2": fc_block("m1_fc2"),
    },
    "m2": {
        "emb": tensor("m2_emb_q", "m2_emb_s"),
        "convs": m2_convs,
        "residual": bool(arch.get("m2_residual", False)),
        "fc": fc_block("m2_fc"),
    },
}
header = ("/* 日格 PWA · 阿耳戈斯端侧小模型权重（" + str(metrics.get("model", "argus-mini-1090k")) + "）\n"
          " * 由 tools/train_model.py + tools/export_model.py 自动生成，请勿手改。\n"
          " * M1：字符词表嵌入 + 多尺度卷积(max+mean) -> 分句意图 8 类（task/chat/past/question/discuss/hypothesis/negation/info）\n"
          " * M2：字符词表嵌入 + 多层空洞卷积(残差) -> 逐字 BIO 槽位（DATE/TIME/PLACE/CORE）\n"
          " * 模型补位 + 影子观察：推理纯本地，不联网、不上传。\n"
          " * 参数量：" + str(metrics["params"]) + "；int8 量化：" + str(metrics["quant_bytes"]) + " 字节。\n"
          " */\n")
js = (header + "(function (g) {\n"
      "  var M = " + json.dumps(model, ensure_ascii=False, separators=(",", ":")) + ";\n"
      "  if (typeof module !== \"undefined\" && module.exports) module.exports = M;\n"
      "  if (g) g.RIGE_ARGUS_MODEL = M;\n"
      "})(typeof window !== \"undefined\" ? window : null);\n")
out = os.path.join(ROOT, "argus-model.js")
open(out, "w", encoding="utf-8").write(js)
print("wrote", out, len(js.encode("utf-8")), "bytes")
print("M1 acc", metrics["m1"]["synthetic_test_acc"], "macroF1", metrics["m1"]["synthetic_test_macro_f1"],
      "c5 agree", metrics["m1"]["corpus5_task_agreement"])
print("M2 spanF1", metrics["m2"]["synthetic_test_span_f1"], "tokAcc", metrics["m2"]["token_acc"],
      "per", metrics["m2"].get("per_slot_f1"))
