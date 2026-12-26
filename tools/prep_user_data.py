# -*- coding: utf-8 -*-
"""把用户提供的 todo_dataset_1000.csv 转成 mini 训练/评估用的逐字 BIO 语料。

字段：id,text,category,time_raw,time_start,time_type,time_precision,location_raw,location,title,subtasks,note
输出：
  tools/data/user_train.jsonl   800 条（训练）
  tools/data/user_eval.jsonl    200 条（留出评估）
  tools/data/user_all.jsonl     1000 条
  tools/data/user_clauses.jsonl 复合句拆出的子句（训练增广，带独立时间/地点/核心跨度）
每条：{id,text,label:"task",spans:[[tag,start,end],...],tags:[...], meta...}

标注口径与合成数据一致：
  DATE=日期/星期/相对日期/频率，TIME=时段/钟点/截止时刻，PLACE=地点/平台，CORE=动作核心。
"""
import csv, json, os, re, random, hashlib, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

# 时段/钟点词（先长后短）
TIME_OF_DAY = [
    "吃完晚饭", "下班路上", "上班路上", "到公司后", "下班前", "下班后", "上班前",
    "放学前", "放学后", "午饭前", "午休时", "晚饭后", "睡前", "开盘前",
    "上午", "下午", "中午", "晚上", "早上", "早晨", "傍晚", "凌晨", "今晚", "明晚", "夜里", "夜间",
]
CLOCK = r"(?:[0-9]{1,2}[:：][0-9]{2}|[0-9一二三四五六七八九十两]+(?:点半|点一刻|点三刻|点整|点(?:[0-9一二三四五六七八九十]+分)?))"
TIME_SUFFIX = r"(?:之前|以前|前|以后|之后)?"
DATE_HEAD = (
    r"(?:每个工作日|每个周末|每周末|每周[一二三四五六日天]?|每天|每晚|每月[0-9一二三四五六七八九十]{1,2}[日号]?|每年|"
    r"上上(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|下下(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|"
    r"上(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|下(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|"
    r"本(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|这(?:个)?(?:周|星期|礼拜)[一二三四五六日天]?|"
    r"(?:周|星期|礼拜)[一二三四五六日天]|"
    r"[0-9]{1,2}月[0-9]{1,2}[日号](?:之前|以前|前)?|"
    r"(?:上上|下下|上|下|本|这)?个?月(?:初|底|中|末)(?:之前|以前|前)?|月底|月末|月初|年底|年末|"
    r"周末|明天|今天|后天|大后天|昨天|前天|今晚|明晚|元旦|春节)"
)
TIME_WORD = "(?:" + "|".join(sorted(TIME_OF_DAY, key=len, reverse=True)) + ")"
TIME_PART = r"(?:" + TIME_WORD + r")?(?:" + CLOCK + r")?" + TIME_SUFFIX
TIME_RE = re.compile(r"(?:" + DATE_HEAD + r")" + TIME_PART + r"|" + TIME_WORD + TIME_PART + r"|" + CLOCK + TIME_SUFFIX)


def time_span_in(text, hint=None):
    """返回文本中时间短语区间 (start,end)。优先用 gold time_raw 字面定位。"""
    if hint:
        pos = text.find(hint)
        if pos >= 0:
            return pos, pos + len(hint)
    # 去掉开头口语提示后再找
    best = None
    for m in TIME_RE.finditer(text):
        s = m.group(0).strip()
        if not s:
            continue
        # 避免把“月”前面的数字截断：扩展检查
        a, b = m.start(), m.end()
        while b < len(text) and text[b] in "之前以后半":
            b += 1
        if best is None or (b - a) > (best[1] - best[0]):
            best = (a, b)
    return best if best else (None, None)


def split_time_phrase(ph):
    """把时间短语拆成 [(tag, piece), ...]，DATE 为日期/频率，TIME 为时段/钟点。"""
    if not ph:
        return []
    m = re.match(DATE_HEAD, ph)
    if m:
        rest = ph[m.end():]
        if rest:
            # 后面像时段/钟点才拆成 TIME；否则整体视为 DATE（如“周末抽空/下周找个时间”）
            if re.match(TIME_WORD, rest) or re.match(CLOCK, rest) or re.match(r"^(?:[0-9一二三四五六七八九十两]+点)", rest):
                return [("DATE", m.group(0)), ("TIME", rest)]
        return [("DATE", ph)]
    return [("TIME", ph)]


def split_clauses(text):
    """按逗号/句号切子句，并把口语填充词并进相邻子句。"""
    parts = [p.strip() for p in re.split(r"[，,；;。！!？?\n]+", text.strip()) if p.strip()]
    filler = re.compile(r"^(?:对了|那个|记一下|记着点|提醒一下|别忘了|别又忘了|谢谢|麻烦|请|好|嗯|哦|另外|还有|顺便|顺路|同时|然后|接着|随后|稍后|再|先)$")
    merged = []
    for i, p in enumerate(parts):
        if filler.match(p):
            if merged and i == len(parts) - 1:
                merged[-1] += "，" + p
            else:
                merged.append("§" + p)
            continue
        if merged and merged[-1].startswith("§"):
            p = merged[-1][1:] + "，" + p
            merged[-1] = p
        else:
            merged.append(p)
    out = []
    for p in merged:
        p = p.lstrip("§")
        if out and len(p) < 4:
            out[-1] += "，" + p
        else:
            out.append(p)
    return out


def raw_place_candidates(loc):
    if not loc:
        return []
    cands = [loc]
    trans = [
        loc.replace("公司", "", 1), loc.replace("小区", "", 1), loc.replace("孩子", "", 1),
        loc.replace("美年", "", 1), loc.replace("门店", ""), loc.replace("社区", "", 1),
        loc.replace("交警大队", "交警队").replace("违章处理", "违章"),
    ]
    for c in trans:
        if c and c not in cands:
            cands.append(c)
    return cands


def find_place_in_clause(clause, loc, raw_loc=None):
    """在子句中定位地点原文，返回 (start,end) 或 None。"""
    if raw_loc:
        p = clause.find(raw_loc)
        if p >= 0:
            return p, p + len(raw_loc)
    for c in raw_place_candidates(loc):
        c = c.strip()
        if len(c) >= 2 or c == "家":
            p = clause.find(c)
            if p >= 0:
                # 避免“家”误中“大家/家里”等；要求前一位不是“大/专/作”等
                if len(c) == 1 and p > 0 and clause[p - 1] in "大家国家专家作家画":
                    continue
                return p, p + len(c)
    # 最长尾缀兜底
    for L in range(min(8, len(loc or "")), 1, -1):
        suf = loc[-L:]
        p = clause.find(suf)
        if p >= 0:
            return p, p + L
    return None


PREFIX_STRIP = re.compile(
    r"^(?:之后|以后|记得|别忘了|别忘记|别又忘了|提醒一下|麻烦|请(?=于|在|务必|记得|帮忙|注意|把|将|各|大家|老师|家长)|帮我|帮忙|千万记得|一定要|务必|"
    r"那个|对了|记一下|记着点|首先|然后|接着|随后|稍后|另外|还有|同时|顺便|顺路|"
    r"还要|还得|还想要|还需要|还(?=去|到|在|来|想|能|会|要|得)|"
    r"先|再|也|就|得|要|需要|应该|该|尽快|抓紧|抽空|有空|去|来|到|往|从|在|用|"
    r"之后|以后|前|把|将|给)+"
)
TRAIL_STRIP = re.compile(r"(?:一下|了好吧|了|啦|吧|啊|呀|哦|呢|吗|好吗|行吗|可以吗|着)$")


def core_span_in_clause(clause, tspan, pspan, action=""):
    """由子句、时间跨度、地点跨度推出动作核心跨度；去掉时间/地点及相邻虚词、句首填充词。"""
    s = clause
    mask = [True] * len(s)
    # 句尾口语提醒（“，别又忘了。“等）整体标 O
    mtail = re.search(r"[，,]?\s*(?:别又忘了|别忘了啊|别忘了|别忘记了|别忘记|记着点|记一下|谢谢)[。！!]?$", s)
    if mtail and mtail.start() > 0:
        for i in range(mtail.start(), len(s)):
            mask[i] = False
    for sp in (tspan, pspan):
        if sp:
            a, b = sp
            for i in range(a, b):
                mask[i] = False
    # 地点前后紧邻的介词/方位词一并视为非核心
    if pspan:
        a, b = pspan
        if a > 0 and s[a - 1] in "在到去往从于用" and mask[a - 1]:
            mask[a - 1] = False
        # “在健身房上瑜伽课”中的“上”是动词的一部分，不能当地点方位词剥掉
        if b < len(s) and s[b] in "上里中内下" and mask[b]:
            if not (s[b] == "上" and (action or "").startswith("上")):
                mask[b] = False
    runs = []
    cur_a = None
    for i, ch in enumerate(s):
        ok = mask[i] and ch not in "，,。；;！!？?、：: \u3000"
        if ok:
            if cur_a is None:
                cur_a = i
        else:
            if cur_a is not None:
                runs.append((cur_a, i))
                cur_a = None
    if cur_a is not None:
        runs.append((cur_a, len(s)))
    cleaned = []
    for a, b in runs:
        txt = s[a:b]
        # 循环去掉句首填充/介词
        while True:
            m = PREFIX_STRIP.match(txt)
            if m and m.end() > 0:
                a += m.end(); txt = txt[m.end():]
                if not txt:
                    break
            else:
                break
        # 去掉句尾语气词
        while True:
            m = TRAIL_STRIP.search(txt)
            if m and m.start() > 0:
                b -= len(m.group(0)); txt = txt[:m.start()]
            else:
                break
        # 过滤“记着点/对了/记得/顺路”等填充词残余
        if txt in ("记着点", "记一下", "别忘了", "别又忘了", "谢谢", "麻烦", "记得", "提醒一下",
                   "那个", "对了", "顺便", "顺路", "先", "再", "还要", "还得", "得", "要", "去", "到", "在"):
            continue
        if len(txt) >= 1:
            cleaned.append((a, a + len(txt), txt))
    if not cleaned:
        return None
    # 选择最长的一段；同长优先靠后（动作通常位于时间/地点之后），避免选中“记得/顺路”
    return max(cleaned, key=lambda x: (len(x[2]), x[0]))


def label_row(row):
    """返回 (spans, clause_objs)。clause_objs 供子句增广使用。"""
    text = row["text"].strip()
    n = 1 if not (row.get("subtasks") or "").strip() else len(row["subtasks"].split("；"))
    clauses = split_clauses(text)
    if len(clauses) != n:
        # 兜底：若切分数量不符，退回整句为一个子句（标注核心仍尽量给出）
        clauses = [text]
        n = 1
    if n == 1:
        sub_objs = [{"action": row.get("title", ""), "loc": row.get("location", ""), "raw_loc": row.get("location_raw", "")}]
    else:
        sub_objs = []
        for sub in row["subtasks"].split("；"):
            p = sub.split("@")
            sub_objs.append({"action": p[0], "loc": p[1] if len(p) > 1 else "", "raw_loc": ""})
    # 句内定位每个子句（按顺序向后查找，避免重复文本错位）
    spans = []
    clause_objs = []
    cursor = 0
    for idx, (cl, so) in enumerate(zip(clauses, sub_objs)):
        start = text.find(cl, cursor)
        if start < 0:
            start = text.find(cl)
        if start < 0:
            start = cursor
        cursor = start + len(cl)
        # ---- 时间 ----
        hint = row.get("time_raw") if idx == 0 else None
        if hint and hint not in cl:
            hint = None
        ta, tb = time_span_in(cl, hint)
        tspan = (ta, tb) if ta is not None and tb > ta else None
        # ---- 地点 ----
        pspan = find_place_in_clause(cl, so.get("loc") or "", so.get("raw_loc") or (row.get("location_raw") if idx == 0 else ""))
        # 如果首个地点没在第一个子句找到，尝试全句找
        if pspan is None and so.get("raw_loc"):
            pass
        # ---- 核心 ----
        cspan = core_span_in_clause(cl, tspan, pspan, so.get("action", ""))
        # 生成局部 spans
        local = []
        if tspan:
            ph = cl[tspan[0]:tspan[1]]
            pos = tspan[0]
            for tag, piece in split_time_phrase(ph):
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
        # 去重叠（时间优先、地点、核心）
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
            "text": cl, "action": so.get("action", ""), "loc": so.get("loc", ""),
            "time_type": row.get("time_type", ""),
            "spans_local": [(tag, a, b) for tag, a, b in fixed],
        })
    # 按起点排序并转成 tag 序列
    spans.sort(key=lambda x: (x[1], x[2]))
    return spans, clause_objs, clauses


def to_tags(text, spans):
    n = len(text)
    tags = ["O"] * n
    last_end = -1
    for tag, a, b in sorted(spans, key=lambda x: (x[1], x[2])):
        a = max(0, a); b = min(n, b)
        if a < last_end:
            a = last_end
        if a >= b:
            continue
        tags[a] = "B-" + tag
        for i in range(a + 1, b):
            tags[i] = "I-" + tag
        last_end = b
    return tags


def row_to_record(row):
    text = row["text"].strip()
    spans, clause_objs, clauses = label_row(row)
    rec = {
        "id": row["id"], "text": text, "label": "task",
        "spans": [[t, a, b] for t, a, b in spans],
        "tags": to_tags(text, spans),
        "meta": {
            "category": row.get("category", ""), "time_raw": row.get("time_raw", ""),
            "time_type": row.get("time_type", ""), "time_precision": row.get("time_precision", ""),
            "location_raw": row.get("location_raw", ""), "location": row.get("location", ""),
            "title": row.get("title", ""), "subtasks": row.get("subtasks", ""),
            "note": row.get("note", ""), "time_start": row.get("time_start", ""),
        },
    }
    clause_recs = []
    for i, co in enumerate(clause_objs):
        cl = co["text"]
        lspans = co["spans_local"]
        clause_recs.append({
            "id": row["id"] + "-c" + str(i + 1), "text": cl, "label": "task",
            "spans": [[t, a, b] for t, a, b in lspans],
            "tags": to_tags(cl, lspans),
            "meta": {"parent": row["id"], "action": co["action"], "loc": co["loc"], "time_type": co["time_type"], "is_clause": True},
        })
    return rec, clause_recs


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DATA, "user_todo_1000.csv")
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    records = []
    clause_records = []
    problems = []
    for row in rows:
        rec, cl = row_to_record(row)
        records.append(rec)
        clause_records += cl
        # 质检：时间/地点/核心是否都标出，且不越界
        tags = rec["tags"]
        has = {t: any(x == t or x.endswith("-" + t) for x in tags) for t in ("DATE", "TIME", "PLACE", "CORE")}
        if not has["PLACE"]:
            problems.append(("no-place", row["id"], row["location"], row["text"]))
        if not has["CORE"]:
            problems.append(("no-core", row["id"], row["title"], row["text"]))
        if not (has["DATE"] or has["TIME"]):
            problems.append(("no-time", row["id"], row["time_raw"], row["text"]))
    # 输出
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "user_all.jsonl"), "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # 固定分层切分：按 time_type 分层，80/20
    rnd = random.Random(20261218)
    by_type = {}
    for r, row in zip(records, rows):
        by_type.setdefault(row.get("time_type", ""), []).append((r, row))
    train, ev = [], []
    for tt, pairs in sorted(by_type.items()):
        rnd.shuffle(pairs)
        k = max(1, int(round(len(pairs) * 0.2))) if len(pairs) >= 5 else 1
        ev += pairs[:k]
        train += pairs[k:]
    train_ids = set(r["id"] for r, _ in train)
    with open(os.path.join(DATA, "user_train.jsonl"), "w", encoding="utf-8") as f:
        for r, _ in train:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(DATA, "user_eval.jsonl"), "w", encoding="utf-8") as f:
        for r, _ in ev:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # 只保留复合句拆出的子句（单任务句与整句重复，不重复计入）
    multi_ids = set()
    for r in records:
        if len([sp for sp in r["spans"] if sp[0] == "CORE"]) > 1:
            multi_ids.add(r["id"])
    clause_records = [c for c in clause_records if c["meta"].get("parent") in multi_ids]
    with open(os.path.join(DATA, "user_clauses.jsonl"), "w", encoding="utf-8") as f:
        for c in clause_records:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    # 从任务句派生硬负例（过去/疑问/假设），补充用户语域下的负类边界；只用于 M1
    negs = []
    for r in records:
        t = r["text"].strip().rstrip("。！!？?")
        # 去掉句首口语词与日期/时间跨度（用已标注跨度重建）
        spans = r["spans"]
        keep = [True] * len(r["text"])
        for tag, a, b in spans:
            if tag in ("DATE", "TIME"):
                for i in range(a, min(b, len(keep))): keep[i] = False
        body = "".join(ch for ch, k in zip(r["text"], keep) if k)
        body = re.sub(r"^[，,、\s]*(?:对了|那个|记得|别忘了|别又忘了|提醒一下|记一下|记着点|麻烦|请|一定要|务必|先|再)+[，,、\s]*", "", body)
        body = re.sub(r"[，,]?\s*(?:别又忘了|别忘了|记着点|记一下|谢谢)[。！!？?]?$", "", body)
        body = body.strip("，,、。！!？? ")
        if len(body) < 3:
            continue
        # 过去叙述
        past = "昨天" + body + "了。"
        negs.append({"text": past, "label": "past", "source": "user_transform", "parent": r["id"]})
        # 疑问
        q = "明天" + body + "吗？"
        negs.append({"text": q, "label": "question", "source": "user_transform", "parent": r["id"]})
        # 假设
        h = "要是" + body + "就好了。"
        negs.append({"text": h, "label": "hypothesis", "source": "user_transform", "parent": r["id"]})
        # 否定（取消）——用开头动作做“不用…了”可能不自然，这里只做一类稳妥的“不想…”
    # 去重
    seen = set(); uniq = []
    for n in negs:
        if n["text"] not in seen:
            seen.add(n["text"]); uniq.append(n)
    with open(os.path.join(DATA, "user_negatives.jsonl"), "w", encoding="utf-8") as f:
        for n in uniq:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    print("rows", len(records), "train", len(train), "eval", len(ev), "multi_clauses", len(clause_records), "negs", len(uniq))
    print("problems", len(problems))
    for p in problems[:25]:
        print("  ", p)
    # 覆盖质检：gold time_raw 是否逐字落在预测 spans
    miss_time = []
    for rec, row in zip(records, rows):
        tags = rec["tags"]; text = rec["text"]
        tr = row.get("time_raw") or ""
        pos = text.find(tr)
        if pos < 0:
            miss_time.append((row["id"], tr, text)); continue
        ok = all(tags[i] in ("B-DATE", "I-DATE", "B-TIME", "I-TIME") for i in range(pos, pos + len(tr)))
        if not ok:
            miss_time.append((row["id"], tr, text, tags))
    print("time_raw fully covered", len(records) - len(miss_time), "/", len(records))
    for x in miss_time[:20]:
        print("  MISS-T", x[:3])
    # 打印抽查
    for rec in records[:3] + records[500:503] + records[800:803]:
        print("\n", rec["text"])
        print("  spans:", [(t, rec["text"][a:b]) for t, a, b in rec["spans"]])


if __name__ == "__main__":
    main()
