# -*- coding: utf-8 -*-
"""把 1000 条教师工作专项任务（todo_dataset_teacher_1000.jsonl）转成 mini 训练/评估语料。

输入字段：id,text,category,time_raw,time_start,time_type,time_precision,location_raw,location,
         title,subtasks(list),recurrence,note
输出：
  tools/data/teacher_all.jsonl       1000 条（BIO + meta）
  tools/data/teacher_train.jsonl     800 条（按 time_type 分层）
  tools/data/teacher_eval.jsonl      200 条（严格留出，不参与训练）
  tools/data/teacher_clauses.jsonl   复合句拆出的子句（仅来自训练集父句）
  tools/data/teacher_negatives.jsonl 由训练句派生的过去/疑问/假设硬负例（仅 M1）
标注口径与既有 user 数据一致：DATE/TIME/PLACE/CORE 逐字 BIO。
"""
import json, os, re, random, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)
import prep_user_data as P


def label_row(row):
    text = row["text"].strip()
    subs = row.get("subtasks") or []
    if not subs:
        subs = [{"title": row.get("title", ""), "location": row.get("location", "")}]
    clauses = P.split_clauses(text)
    if len(clauses) != len(subs):
        # 兜底：单子句整句处理
        clauses = [text]
        subs = subs[:1]
    spans = []
    clause_objs = []
    cursor = 0
    for idx, (cl, so) in enumerate(zip(clauses, subs)):
        start = text.find(cl, cursor)
        if start < 0:
            start = text.find(cl)
        if start < 0:
            start = cursor
        cursor = start + len(cl)
        hint = row.get("time_raw") if idx == 0 else None
        if hint and hint not in cl:
            hint = None
        ta, tb = P.time_span_in(cl, hint)
        tspan = (ta, tb) if ta is not None and tb is not None and tb > ta else None
        loc = so.get("location") or (row.get("location") if idx == 0 else "")
        raw_loc = row.get("location_raw") if idx == 0 else None
        pspan = P.find_place_in_clause(cl, loc or "", raw_loc or "")
        cspan = P.core_span_in_clause(cl, tspan, pspan, so.get("title") or row.get("title", ""))
        local = []
        if tspan:
            ph = cl[tspan[0]:tspan[1]]
            pos = tspan[0]
            for tag, piece in P.split_time_phrase(ph):
                if piece:
                    pp = cl.find(piece, pos)
                    if pp < 0:
                        pp = pos
                    local.append((tag, pp, pp + len(piece)))
                    pos = pp + len(piece)
        if pspan:
            local.append(("PLACE", pspan[0], pspan[1]))
        if cspan:
            local.append(("CORE", cspan[0], cspan[1]))
        local.sort(key=lambda x: (x[1], x[2]))
        fixed = []
        last_end = -1
        for tag, a, b in local:
            if a < last_end:
                a = last_end
            if b > a:
                fixed.append((tag, a, b))
                last_end = b
        for tag, a, b in fixed:
            spans.append((tag, start + a, start + b))
        clause_objs.append({
            "text": cl, "action": so.get("title") or row.get("title", ""),
            "loc": loc or "", "time_type": row.get("time_type", ""),
            "spans_local": [(tag, a, b) for tag, a, b in fixed],
        })
    spans.sort(key=lambda x: (x[1], x[2]))
    return spans, clause_objs, clauses


def row_to_record(row):
    text = row["text"].strip()
    spans, clause_objs, clauses = label_row(row)
    rec = {
        "id": row["id"], "text": text, "label": "task",
        "spans": [[t, a, b] for t, a, b in spans],
        "tags": P.to_tags(text, spans),
        "meta": {
            "category": row.get("category", ""), "time_raw": row.get("time_raw", ""),
            "time_type": row.get("time_type", ""), "time_precision": row.get("time_precision", ""),
            "time_confidence": row.get("time_confidence", ""), "recurrence": row.get("recurrence", ""),
            "location_raw": row.get("location_raw", ""), "location": row.get("location", ""),
            "location_type": row.get("location_type", ""), "title": row.get("title", ""),
            "subtasks": row.get("subtasks", []), "note": row.get("note", ""),
            "time_start": row.get("time_start", ""),
        },
    }
    clause_recs = []
    for i, co in enumerate(clause_objs):
        cl = co["text"]
        lspans = co["spans_local"]
        clause_recs.append({
            "id": row["id"] + "-c" + str(i + 1), "text": cl, "label": "task",
            "spans": [[t, a, b] for t, a, b in lspans],
            "tags": P.to_tags(cl, lspans),
            "meta": {"parent": row["id"], "action": co["action"], "loc": co["loc"],
                     "time_type": co["time_type"], "is_clause": True},
        })
    return rec, clause_recs


def derive_negatives(rec):
    """由任务句重建 body，生成过去/疑问/假设三类硬负例（与 user 数据同口径）。"""
    text = rec["text"].strip()
    keep = [True] * len(text)
    for tag, a, b in rec["spans"]:
        if tag in ("DATE", "TIME"):
            for i in range(a, min(b, len(keep))):
                keep[i] = False
    body = "".join(ch for ch, k in zip(text, keep) if k)
    body = re.sub(r"^[，,、\s]*(?:对了|那个|记得|别忘了|别又忘了|提醒一下|记一下|记着点|麻烦|请|一定要|务必|先|再)+[，,、\s]*", "", body)
    body = re.sub(r"[，,]?\s*(?:别又忘了|别忘了|记着点|记一下|谢谢)[。！!？?]?$", "", body)
    body = body.strip("，,、。！!？? ")
    if len(body) < 3:
        return []
    return [
        {"text": "昨天" + body + "了。", "label": "past", "source": "teacher_transform", "parent": rec["id"]},
        {"text": "明天" + body + "吗？", "label": "question", "source": "teacher_transform", "parent": rec["id"]},
        {"text": "要是" + body + "就好了。", "label": "hypothesis", "source": "teacher_transform", "parent": rec["id"]},
    ]


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DATA, "teacher_1000.jsonl")
    rows = [json.loads(l) for l in open(src, encoding="utf-8") if l.strip()]
    records, clause_recs, problems = [], [], []
    for row in rows:
        rec, cls = row_to_record(row)
        records.append(rec)
        clause_recs += cls
        tags = rec["tags"]
        has = {t: any(x == t or x.endswith("-" + t) for x in tags) for t in ("DATE", "TIME", "PLACE", "CORE")}
        if not has["PLACE"]:
            problems.append(("no-place", row["id"], row["location"], row["text"]))
        if not has["CORE"]:
            problems.append(("no-core", row["id"], row["title"], row["text"]))
        if not (has["DATE"] or has["TIME"]):
            problems.append(("no-time", row["id"], row["time_raw"], row["text"]))

    with open(os.path.join(DATA, "teacher_all.jsonl"), "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 按 time_type 分层 80/20
    rnd = random.Random(20261227)
    by_type = defaultdict(list)
    for r, row in zip(records, rows):
        by_type[row.get("time_type", "")].append((r, row))
    train, ev = [], []
    for tt, pairs in sorted(by_type.items()):
        rnd.shuffle(pairs)
        k = max(1, int(round(len(pairs) * 0.2))) if len(pairs) >= 5 else 1
        ev += pairs[:k]
        train += pairs[k:]
    train_ids = set(r["id"] for r, _ in train)
    with open(os.path.join(DATA, "teacher_train.jsonl"), "w", encoding="utf-8") as f:
        for r, _ in train:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(DATA, "teacher_eval.jsonl"), "w", encoding="utf-8") as f:
        for r, _ in ev:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 子句只保留复合句（多 CORE），且父句必须在训练集
    multi_ids = set(r["id"] for r in records if sum(1 for sp in r["spans"] if sp[0] == "CORE") > 1)
    keep_cl = [c for c in clause_recs if c["meta"].get("parent") in multi_ids and c["meta"].get("parent") in train_ids]
    with open(os.path.join(DATA, "teacher_clauses.jsonl"), "w", encoding="utf-8") as f:
        for c in keep_cl:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    negs, seen = [], set()
    for r in records:
        if r["id"] not in train_ids:
            continue
        for n in derive_negatives(r):
            if n["text"] not in seen:
                seen.add(n["text"])
                negs.append(n)
    with open(os.path.join(DATA, "teacher_negatives.jsonl"), "w", encoding="utf-8") as f:
        for n in negs:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")

    print("rows", len(records), "train", len(train), "eval", len(ev),
          "clauses", len(keep_cl), "negs", len(negs))
    print("problems", len(problems))
    for p in problems[:15]:
        print("  ", p)
    # time_raw 逐字覆盖质检
    miss = []
    for rec, row in zip(records, rows):
        tr = row.get("time_raw") or ""
        pos = rec["text"].find(tr)
        if pos < 0:
            miss.append((row["id"], tr, rec["text"])); continue
        if not all(rec["tags"][i] in ("B-DATE", "I-DATE", "B-TIME", "I-TIME") for i in range(pos, pos + len(tr))):
            miss.append((row["id"], tr, rec["text"], rec["tags"]))
    print("time_raw fully covered", len(records) - len(miss), "/", len(records))
    for x in miss[:10]:
        print("  MISS-T", x[:3])
    # 抽查
    for i in (0, 545, 800, 860, 950):
        rec = records[i]
        print("\n", rec["text"])
        print("  spans:", [(t, rec["text"][a:b]) for t, a, b in rec["spans"]])


if __name__ == "__main__":
    main()
