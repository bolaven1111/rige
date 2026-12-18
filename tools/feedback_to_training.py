# -*- coding: utf-8 -*-
"""把 App 导出的“日格训练反馈-*.jsonl”转成 mini 训练语料。

输入（App 导出，每行一个 JSON）：
  {"kind":"label","text":"...","label":"task|not_task","title":"...","date":"","time":"","place":"...","source":"manual|edit|confirm|assist|reject"}
  {"kind":"shadow", ...}   # 分歧记录，仅另存为 hard 集，不直接当标签

输出：
  tools/data/feedback_clauses.jsonl  -> 训练脚本自动加载（M1 标签；有可定位槽位的 task 同时生成 M2 BIO）
  tools/data/feedback_shadow.jsonl   -> 影子分歧样本（供离线对照/人工审核，不参与训练）
用法：
  python3 tools/feedback_to_training.py path/to/日格训练反馈-YYYY-MM-DD.jsonl
"""
import os, sys, json
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prep_user_data as prep

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


def label_one(item, name_map):
    text = prep.re.sub(r"\s+", "", str(item.get("text") or ""))
    if len(text) < 2 or len(text) > 60:
        return None
    raw_label = item.get("label")
    if raw_label == "not_task":
        return {"text": text, "label": "info", "source": "feedback:" + str(item.get("source") or "reject")}
    if raw_label != "task":
        return None
    # 时间跨度
    ta, tb = prep.time_span_in(text, None)
    tspan = (ta, tb) if ta is not None and tb > ta else None
    # 地点跨度
    place = str(item.get("place") or "")
    pspan = prep.find_place_in_clause(text, place, None) if place else None
    action = str(item.get("title") or "")
    cspan = prep.core_span_in_clause(text, tspan, pspan, action) if (tspan or pspan or action) else None
    spans = []
    if tspan:
        ph = text[tspan[0]:tspan[1]]
        pos = tspan[0]
        for tag, piece in prep.split_time_phrase(ph):
            pp = text.find(piece, pos)
            if pp < 0:
                pp = pos
            if piece:
                spans.append((tag, pp, pp + len(piece)))
                pos = pp + len(piece)
    if pspan:
        spans.append(("PLACE", pspan[0], pspan[1]))
    if cspan:
        spans.append(("CORE", cspan[0], cspan[1]))
    # 去重叠
    spans.sort(key=lambda x: (x[1], x[2]))
    fixed = []
    last_end = -1
    for tag, a, b in spans:
        if a < last_end:
            a = last_end
        if b > a:
            fixed.append((tag, a, b))
            last_end = b
    rec = {
        "id": "fb-" + str(item.get("ts") or len(name_map)),
        "text": text, "label": "task",
        "source": "feedback:" + str(item.get("source") or "confirm"),
        "meta": {"title": action, "place": place},
    }
    if fixed:
        rec["spans"] = [[t, a, b] for t, a, b in fixed]
        rec["tags"] = prep.to_tags(text, fixed)
    return rec


def main():
    if len(sys.argv) < 2:
        print("用法: python3 tools/feedback_to_training.py <导出的.jsonl>")
        sys.exit(2)
    src = sys.argv[1]
    items, shadows = [], []
    for line in open(src, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if obj.get("kind") == "shadow":
            shadows.append(obj)
        elif obj.get("kind") == "label":
            items.append(obj)
    os.makedirs(DATA, exist_ok=True)
    seen = set()
    out = []
    for item in items:
        rec = label_one(item, seen)
        if not rec:
            continue
        key = rec["text"] + "|" + rec["label"]
        if key in seen:
            continue
        seen.add(key)
        out.append(rec)
    with open(os.path.join(DATA, "feedback_clauses.jsonl"), "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(DATA, "feedback_shadow.jsonl"), "w", encoding="utf-8") as f:
        for r in shadows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    c = Counter(r["label"] for r in out)
    print("反馈条目", len(items), "-> 训练样本", len(out), dict(c), "| shadow", len(shadows))
    for r in out[:8]:
        print("  ", r["label"], r["text"], "| spans:", [(t, r["text"][a:b]) for t, a, b in r.get("spans", [])])


if __name__ == "__main__":
    main()
