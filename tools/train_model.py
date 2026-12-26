# -*- coding: utf-8 -*-
"""训练/评估/量化导出 阿耳戈斯端侧小模型 argus-mini-0.4（守卫 Guard 的补位模型）。

架构（ultra，约 97 万参数，<=100 万预算）：
  M1：显式字符词表嵌入(dim=64) -> 多尺度卷积(k=1/3/5, 224ch, max+mean 池化) -> FC(352) -> 8 类意图
  M2：显式字符词表嵌入(dim=48) -> 3 层空洞卷积(k=3, dil=1/2/4, 176ch, 残差) -> 逐字 9 类 BIO
训练语料：
  1) 合成训练集 tools/data/train.jsonl（多模板、多槽位）
  2) 七套历史语料切句（弱标签教师：仅 legacy/open 明确任务与过滤后的负例）
  3) 用户任务数据集 tools/data/user_tasks（1000 条，gold 时间/地点/标题派生 BIO）
  4) 用户语域派生硬负例（过去/疑问/假设）
  5) 反馈闭环导入的本地样本 tools/data/feedback_clauses.jsonl（若存在）
运行：
  python3 tools/train_model.py --profile ultra
  python3 tools/train_model.py --profile ultra --user-data all   # 最终部署版
产物：tools/model_raw.npz、tools/model_state.pt、tools/model_metrics.json、tools/model_fixtures.json
"""
import json, os, math, time, random, copy, re, argparse, hashlib
from collections import Counter
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
LABELS = ["task", "chat", "past", "question", "discuss", "hypothesis", "negation", "info"]
TAGS = ["O", "B-DATE", "I-DATE", "B-TIME", "I-TIME", "B-PLACE", "I-PLACE", "B-CORE", "I-CORE"]
UNK_ROWS = 128
BASE_SEED = 20261218

PROFILES = {
    # 兼容旧规模（快速调试用）
    "small": {"version": "argus-mini-0.4", "dim1": 24, "ch1": 48, "fc1": 64, "pool": "max",
              "dim2": 16, "ch2": 48, "dils": [1, 2], "residual": False,
              "drop": 0.15, "drop2": 0.0, "ls": 0.03, "wd": 3e-4, "epochs1": 8, "epochs2": 8},
    # 约 97 万参数（<=100 万），0.4 最终候选
    "ultra": {"version": "argus-mini-0.4", "dim1": 64, "ch1": 224, "fc1": 352, "pool": "maxmean",
              "dim2": 48, "ch2": 176, "dils": [1, 2, 4], "residual": True,
              "drop": 0.28, "drop2": 0.08, "ls": 0.03, "wd": 3e-4, "epochs1": 12, "epochs2": 12},
    # V4 / mini 0.5：放宽到约 128 万参数，吸收文档级/篇章级数据（用户已允许 >100 万）
    "ultra5": {"version": "argus-mini-1090k", "dim1": 72, "ch1": 240, "fc1": 384, "pool": "maxmean",
               "dim2": 48, "ch2": 176, "dils": [1, 2, 4], "residual": True,
               "drop": 0.28, "drop2": 0.08, "ls": 0.03, "wd": 3e-4, "epochs1": 12, "epochs2": 12},
    # V4.1 / mini 1770K：教师专项 1000 条接入，参数量扩到约 177 万（约为 1090K 的 1.63 倍）
    "ultra6": {"version": "argus-mini-1770k", "dim1": 96, "ch1": 320, "fc1": 480, "pool": "maxmean",
               "dim2": 64, "ch2": 224, "dils": [1, 2, 4], "residual": True,
               "drop": 0.30, "drop2": 0.10, "ls": 0.03, "wd": 3e-4, "epochs1": 14, "epochs2": 14},
}

CFG = dict(PROFILES["ultra"])
VOCAB = ""
CHAR2ID = {}
EMB_ROWS = 0


def fnv1a(ch):
    h = 2166136261
    for c in ch:
        h ^= ord(c)
        h = (h * 16777619) & 0xffffffff
    return h & 0xffffffff


def build_vocab(texts):
    global VOCAB, CHAR2ID, EMB_ROWS
    cnt = Counter()
    for t in texts:
        for ch in t:
            if ch.isspace():
                continue
            cnt[ch] += 1
    chars = [ch for ch, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]
    VOCAB = "".join(chars)
    CHAR2ID = {ch: i for i, ch in enumerate(chars)}
    EMB_ROWS = len(chars) + UNK_ROWS
    return EMB_ROWS


def text_ids(text):
    out = []
    V = len(VOCAB)
    for ch in text:
        idx = CHAR2ID.get(ch)
        if idx is None:
            idx = V + (fnv1a(ch) % UNK_ROWS)
        out.append(idx)
    return out


def read_jsonl(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_split(name):
    rows = read_jsonl(os.path.join(DATA, name + ".jsonl"))
    for x in rows:
        x["ids"] = text_ids(x["text"])
    return rows


def attach_ids(rows):
    for x in rows:
        x["ids"] = text_ids(x["text"])
    return rows


class M1(nn.Module):
    def __init__(self):
        super().__init__()
        d1, ch1, fc1 = CFG["dim1"], CFG["ch1"], CFG["fc1"]
        self.emb = nn.Embedding(EMB_ROWS, d1)
        self.convs = nn.ModuleList([nn.Conv1d(d1, ch1, k, padding=k // 2) for k in (1, 3, 5)])
        mult = 2 if CFG.get("pool") == "maxmean" else 1
        self.fc1 = nn.Linear(ch1 * 3 * mult, fc1)
        self.drop = nn.Dropout(CFG.get("drop", 0.0))
        self.fc2 = nn.Linear(fc1, len(LABELS))

    def forward(self, idx, mask):
        T = idx.shape[1]
        e = self.emb(idx).transpose(1, 2)
        e = e * mask[:, None, :].to(e.dtype)
        outs = []
        for c in self.convs:
            h = F.relu(c(e))
            h = h * mask[:, None, :].to(h.dtype)
            mx = h.masked_fill(~mask[:, None, :], -1e4).max(dim=2).values
            outs.append(mx)
            if CFG.get("pool") == "maxmean":
                ln = mask.sum(dim=1).clamp(min=1).to(h.dtype)
                outs.append(h.sum(dim=2) / ln[:, None])
        z = self.drop(F.relu(self.fc1(torch.cat(outs, 1))))
        return self.fc2(z)


class M2(nn.Module):
    def __init__(self):
        super().__init__()
        d2, ch2 = CFG["dim2"], CFG["ch2"]
        self.emb = nn.Embedding(EMB_ROWS, d2)
        self.convs = nn.ModuleList()
        ein = d2
        for dil in CFG["dils"]:
            k = 3
            self.convs.append(nn.Conv1d(ein, ch2, k, padding=((k - 1) * dil) // 2, dilation=dil))
            ein = ch2
        self.fc = nn.Linear(ch2, len(TAGS))

    def forward(self, idx, mask=None):
        e = self.emb(idx).transpose(1, 2)
        if mask is not None:
            e = e * mask[:, None, :].to(e.dtype)
        if self.training and CFG.get("drop2", 0) > 0:
            e = F.dropout(e, p=CFG["drop2"])
        h = F.relu(self.convs[0](e))
        for i in range(1, len(self.convs)):
            nh = self.convs[i](h)
            if CFG.get("residual") and i == len(self.convs) - 1:
                nh = nh + h
            h = F.relu(nh)
        return self.fc(h.transpose(1, 2))


def batch_m1(rows, idxs):
    xs = [rows[i] for i in idxs]
    T = max(len(x["ids"]) for x in xs)
    ii = torch.zeros(len(xs), T, dtype=torch.long)
    mk = torch.zeros(len(xs), T, dtype=torch.bool)
    yy = torch.empty(len(xs), dtype=torch.long)
    for k, x in enumerate(xs):
        L = len(x["ids"])
        if L:
            ii[k, :L] = torch.tensor(x["ids"])
            mk[k, :L] = True
        yy[k] = LABELS.index(x["label"])
    return ii, mk, yy, xs


def train_m1(tr, va, epochs=12):
    model = M1()
    opt = torch.optim.Adam(model.parameters(), lr=2.5e-3, weight_decay=CFG.get("wd", 1e-4))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs), eta_min=2e-4)
    cnt = Counter(x["label"] for x in tr)
    w = torch.tensor([(len(tr) / (len(LABELS) * max(1, cnt[l]))) ** 0.55 for l in LABELS], dtype=torch.float)
    rng = random.Random(11)
    best = -1
    best_state = None
    for ep in range(epochs):
        model.train()
        idx = list(range(len(tr)))
        rng.shuffle(idx)
        loss_sum = 0
        nb = 0
        t0 = time.time()
        for s in range(0, len(idx), 256):
            ii, mk, yy, xs = batch_m1(tr, idx[s:s + 256])
            logits = model(ii, mk)
            loss = F.cross_entropy(logits, yy, weight=w, label_smoothing=CFG.get("ls", 0.0))
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            loss_sum += loss.item()
            nb += 1
        sched.step()
        acc, mf1, f1s = eval_m1(model, va)
        print("M1 ep%d loss %.3f val_acc %.4f val_macroF1 %.4f (%.1fs)" % (ep + 1, loss_sum / max(1, nb), acc, mf1, time.time() - t0), flush=True)
        if acc > best:
            best = acc
            best_state = copy.deepcopy(model.state_dict())
    if best_state is not None:
        model.load_state_dict(best_state)
    return model


@torch.no_grad()
def m1_preds(model, rows, bs=256):
    model.eval()
    preds = []
    probs = []
    for s in range(0, len(rows), bs):
        chunk = rows[s:s + bs]
        ii, mk, yy, xs = batch_m1(chunk, list(range(len(chunk))))
        p = F.softmax(model(ii, mk), 1)
        probs.append(p.numpy())
        preds += p.argmax(1).tolist()
    return preds, np.vstack(probs) if probs else np.zeros((0, len(LABELS)))


def macro_f1(preds, gold, n=len(LABELS)):
    f1s = []
    for c in range(n):
        tp = sum(1 for a, b in zip(preds, gold) if a == c and b == c)
        fp = sum(1 for a, b in zip(preds, gold) if a == c and b != c)
        fn = sum(1 for a, b in zip(preds, gold) if a != c and b == c)
        pre = tp / (tp + fp) if tp + fp else 0
        rec = tp / (tp + fn) if tp + fn else 0
        f1s.append(round(2 * pre * rec / (pre + rec), 4) if pre + rec else 0.0)
    return f1s


def eval_m1(model, rows):
    preds, probs = m1_preds(model, rows)
    gold = [LABELS.index(x["label"]) for x in rows]
    acc = sum(int(a == b) for a, b in zip(preds, gold)) / max(1, len(gold))
    f1s = macro_f1(preds, gold)
    return acc, sum(f1s) / len(f1s), f1s


def train_m2(tr, va, epochs=12):
    model = M2()
    opt = torch.optim.Adam(model.parameters(), lr=2.2e-3, weight_decay=CFG.get("wd", 1e-4))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs), eta_min=2e-4)
    tagc = Counter(t for x in tr for t in x["tags"])
    total_tok = sum(tagc.values())
    w = torch.tensor([((total_tok / (len(TAGS) * tagc[t])) ** 0.55 if tagc[t] else 1.0) for t in TAGS], dtype=torch.float)
    w[0] = 0.32
    rng = random.Random(22)
    best = -1
    best_state = None
    for ep in range(epochs):
        model.train()
        idx = list(range(len(tr)))
        rng.shuffle(idx)
        loss_sum = 0
        nb = 0
        t0 = time.time()
        for s in range(0, len(idx), 160):
            xs = [tr[i] for i in idx[s:s + 160]]
            T = max(len(x["ids"]) for x in xs)
            ii = torch.zeros(len(xs), T, dtype=torch.long)
            tags = torch.full((len(xs), T), -100, dtype=torch.long)
            mk = torch.zeros(len(xs), T, dtype=torch.bool)
            for k, x in enumerate(xs):
                L = len(x["ids"])
                ii[k, :L] = torch.tensor(x["ids"])
                mk[k, :L] = True
                tags[k, :L] = torch.tensor([TAGS.index(t) for t in x["tags"]])
            logits = model(ii, mk)
            loss = F.cross_entropy(logits.reshape(-1, len(TAGS)), tags.reshape(-1), weight=w, ignore_index=-100)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            loss_sum += loss.item()
            nb += 1
        sched.step()
        f1, acc = eval_m2(model, va)
        print("M2 ep%d loss %.3f val_tok_acc %.4f val_span_f1 %.4f (%.1fs)" % (ep + 1, loss_sum / max(1, nb), acc, f1, time.time() - t0), flush=True)
        if f1 > best:
            best = f1
            best_state = copy.deepcopy(model.state_dict())
    if best_state is not None:
        model.load_state_dict(best_state)
    return model


def viterbi(logits):
    T, C = len(logits), len(logits[0])
    NEG = -1e30

    def ok(p, c):
        if c == 0 or TAGS[c].startswith("B-"):
            return True
        if TAGS[c].startswith("I-"):
            x = TAGS[c][2:]
            return TAGS[p] in ("B-" + x, "I-" + x)
        return False

    dp = [[NEG] * C for _ in range(T)]
    bk = [[0] * C for _ in range(T)]
    for c in range(C):
        dp[0][c] = logits[0][c]
    for t in range(1, T):
        for c in range(C):
            best = NEG
            arg = 0
            for p in range(C):
                if not ok(p, c):
                    continue
                v = dp[t - 1][p]
                if v > best:
                    best = v
                    arg = p
            dp[t][c] = best + logits[t][c]
            bk[t][c] = arg
    cur = max(range(C), key=lambda c: dp[T - 1][c])
    out = [cur]
    for t in range(T - 1, 0, -1):
        cur = bk[t][cur]
        out.append(cur)
    return out[::-1]


def spans_from_tags(tags):
    spans = []
    cur = None
    for i, t in enumerate(tags):
        if t.startswith("B-"):
            if cur:
                spans.append(cur)
            cur = [t[2:], i, i + 1]
        elif t.startswith("I-") and cur and cur[0] == t[2:]:
            cur[2] = i + 1
        else:
            if cur:
                spans.append(cur)
                cur = None
    if cur:
        spans.append(cur)
    return spans


def span_metrics(gold_rows, pred_tags):
    tp = fp = fn = 0
    per = {"DATE": [0, 0, 0], "TIME": [0, 0, 0], "PLACE": [0, 0, 0], "CORE": [0, 0, 0]}
    for x, pt in zip(gold_rows, pred_tags):
        g = set(tuple(s) for s in spans_from_tags(x["tags"]))
        p = set(tuple(s) for s in spans_from_tags(pt))
        tp += len(g & p)
        fp += len(p - g)
        fn += len(g - p)
        for typ in per:
            gg = set(s for s in g if s[0] == typ)
            pp = set(s for s in p if s[0] == typ)
            per[typ][0] += len(gg & pp)
            per[typ][1] += len(pp - gg)
            per[typ][2] += len(gg - pp)
    pre = tp / (tp + fp) if tp + fp else 0
    rec = tp / (tp + fn) if tp + fn else 0
    per_f1 = {}
    for typ, (a, b, c) in per.items():
        pr = a / (a + b) if a + b else 0
        rc = a / (a + c) if a + c else 0
        per_f1[typ] = round(2 * pr * rc / (pr + rc), 4) if pr + rc else 0.0
    return (2 * pre * rec / (pre + rec) if pre + rec else 0), pre, rec, per_f1


@torch.no_grad()
def m2_preds(model, rows, bs=256):
    model.eval()
    out = []
    for s in range(0, len(rows), bs):
        xs = rows[s:s + bs]
        T = max(len(x["ids"]) for x in xs)
        ii = torch.zeros(len(xs), T, dtype=torch.long)
        mk = torch.zeros(len(xs), T, dtype=torch.bool)
        for k, x in enumerate(xs):
            ii[k, :len(x["ids"])] = torch.tensor(x["ids"])
            mk[k, :len(x["ids"])] = True
        logits = model(ii, mk).numpy()
        for k, x in enumerate(xs):
            L = len(x["ids"])
            ids = viterbi(logits[k, :L].tolist())
            out.append([TAGS[j] for j in ids])
    return out


def eval_m2(model, rows):
    rows = [x for x in rows if x.get("tags") and len(x["tags"]) == len(x["text"])]
    preds = m2_preds(model, rows)
    f1, pre, rec, per = span_metrics(rows, preds)
    correct = tot = 0
    for x, pt in zip(rows, preds):
        tot += len(x["tags"])
        correct += sum(int(a == b) for a, b in zip(x["tags"], pt))
    return f1, (correct / tot if tot else 0)


# ---------- 量化：按行（输出通道/词行）对称 int8 ----------
def qrows(mat):
    a = np.asarray(mat, dtype=np.float32)
    R = a.shape[0]
    flat = a.reshape(R, -1)
    scales = (np.abs(flat).max(axis=1) / 127.0)
    scales = np.where(scales > 0, scales, 1.0).astype(np.float32)
    q = np.clip(np.round(flat / scales[:, None]), -127, 127).astype(np.int8).reshape(a.shape)
    return q, scales


def dqrows(q, scales):
    q = np.asarray(q)
    s = np.asarray(scales, dtype=np.float32)
    return q.astype(np.float32) * s.reshape((-1,) + (1,) * (q.ndim - 1))


def build_datasets(args):
    tr_syn = read_jsonl(os.path.join(DATA, "train.jsonl"))
    va_syn = read_jsonl(os.path.join(DATA, "val.jsonl"))
    te_syn = read_jsonl(os.path.join(DATA, "test.jsonl"))
    corpus = read_jsonl(os.path.join(DATA, "corpus_clauses.jsonl"))
    # V4 文档级数据（篇章角色/校方后续/金额条款/责任人行动项）：仅用于 0.5 训练与 OOD 评估
    v4_train = read_jsonl(os.path.join(DATA, "v4_train.jsonl"))
    v4_eval = read_jsonl(os.path.join(DATA, "v4_eval.jsonl"))
    tr_syn = tr_syn + v4_train
    te_syn = te_syn + v4_eval
    # 教师工作专项 1000 条（800 训练 / 200 严格留出；--teacher-data all 时并入训练）
    teacher_all = read_jsonl(os.path.join(DATA, "teacher_all.jsonl"))
    t_tr_rows = read_jsonl(os.path.join(DATA, "teacher_train.jsonl"))
    t_ev_rows = read_jsonl(os.path.join(DATA, "teacher_eval.jsonl"))
    t_cl_rows = read_jsonl(os.path.join(DATA, "teacher_clauses.jsonl"))
    t_ng_rows = read_jsonl(os.path.join(DATA, "teacher_negatives.jsonl"))
    # 词表：所有训练/评估可见文本（无标签泄漏，纯字符集合）
    all_texts = [x["text"] for x in tr_syn + va_syn + te_syn + corpus]
    if args.user_data != "none":
        for fn in ("user_train.jsonl", "user_clauses.jsonl", "user_negatives.jsonl"):
            all_texts += [x["text"] for x in read_jsonl(os.path.join(DATA, fn))]
        if args.user_data == "all":
            all_texts += [x["text"] for x in read_jsonl(os.path.join(DATA, "user_eval.jsonl"))]
    if args.teacher_data != "none":
        all_texts += [x["text"] for x in teacher_all if x.get("text")]
        all_texts += [x["text"] for x in t_cl_rows if x.get("text")]
        all_texts += [x["text"] for x in t_ng_rows if x.get("text")]
    attach_extra = read_jsonl(os.path.join(DATA, "feedback_clauses.jsonl")) if args.feedback else []
    all_texts += [x["text"] for x in attach_extra]
    V = build_vocab(all_texts)
    print("vocab chars %d + unk %d = emb rows %d" % (V - UNK_ROWS, UNK_ROWS, V), flush=True)

    # 语料弱标签筛选（沿用 3.0-3.2 口径）
    corpus_tr = [x for x in corpus if x.get("suite") != 5]
    c5 = [x for x in corpus if x.get("suite") == 5]

    def clean_task_clause(x):
        t = x["text"]
        if re.search(r"[【】@：:；;]", t):
            return False
        if re.match(r"^(?:时间|地点|内容|主题|参会人员|备注|地址|电话|对象|范围)\s", t):
            return False
        if len(t) <= 8 and ("地点" in t or "召开" in t):
            return False
        return len(t) <= 30

    c_task = [x for x in corpus_tr if x["label"] == "task" and x.get("src") in ("legacy", "open") and clean_task_clause(x)]

    def keep_corpus_negative(x):
        t = x["text"]
        if not (2 <= len(t) <= 45):
            return False
        if len(t) <= 18 and re.search(r"[去买取交还洗做带拿送把将寄修换查写订约领填]", t):
            if re.search(r"(可以|大家|试试|尝尝|接上|接后面|了|吗|？|谢谢|感谢|通知|接龙|群里|群文件|邮箱|@|会议|活动|培训|教研|学校|老师|家长|学生|班级|回复|请知悉|另行|已|制度|规定|要求|安排|名单|统计|上报|报送|转发)", t):
                return True
            return False
        return True

    c_other = [x for x in corpus_tr if x["label"] != "task" and keep_corpus_negative(x)]
    rng0 = random.Random(9)
    c_pick = rng0.sample(c_task, min(500, len(c_task))) + c_other

    user_train, user_eval, user_clauses, user_negs = [], [], [], []
    if args.user_data != "none":
        user_train = read_jsonl(os.path.join(DATA, "user_train.jsonl"))
        user_clauses = read_jsonl(os.path.join(DATA, "user_clauses.jsonl"))
        user_negs = read_jsonl(os.path.join(DATA, "user_negatives.jsonl"))
        user_eval = read_jsonl(os.path.join(DATA, "user_eval.jsonl"))
        if args.user_data == "all":
            # 最终部署版：把留出 200 也并入训练（指标另存，不冒充 cold holdout）
            train_ids = set(x["id"] for x in user_train)
            all_rows = read_jsonl(os.path.join(DATA, "user_all.jsonl"))
            extra = [x for x in all_rows if x["id"] not in train_ids]
            user_train = user_train + extra
    # 给用户数据附加权重（注入领域分布但不冲垮合成负例）
    def repeat_rows(rows, times, tag):
        out = []
        for _ in range(times):
            for x in rows:
                y = dict(x)
                y["_src"] = tag
                out.append(y)
        return out

    u_tr = repeat_rows(user_train, args.user_repeat, "user")
    u_cl = repeat_rows(user_clauses, 1, "user_clause")
    u_ng = repeat_rows(user_negs, 1, "user_neg")
    fb = repeat_rows(attach_extra, 1, "feedback") if attach_extra else []
    fb_pos = [x for x in fb if x.get("label") == "task"]
    fb_neg = [x for x in fb if x.get("label") != "task"]

    teacher_eval = []
    t_tr = t_cl = t_ng = []
    if args.teacher_data != "none":
        t_use = list(t_tr_rows)
        if args.teacher_data == "all":
            t_use += t_ev_rows
        t_tr = repeat_rows(t_use, args.teacher_repeat, "teacher")
        t_cl = repeat_rows(t_cl_rows, 1, "teacher_clause")
        t_ng = repeat_rows(t_ng_rows, 1, "teacher_neg")
        teacher_eval = read_jsonl(os.path.join(DATA, "teacher_eval.jsonl"))

    tr_m1 = tr_syn + c_pick + u_tr + u_cl + u_ng + fb + t_tr + t_cl + t_ng
    va_m1 = va_syn
    te_m1 = te_syn

    def has_tags(x):
        return x.get("tags") and len(x["tags"]) == len(x["text"])

    m2_pool = tr_syn + u_tr + u_cl + fb_pos + t_tr + t_cl
    tr_m2 = [x for x in m2_pool if has_tags(x)]
    va_m2 = [x for x in va_syn if has_tags(x)]
    te_m2 = [x for x in te_syn if has_tags(x)]
    u_ev = user_eval if args.user_data == "train" else []
    for x in tr_m1 + va_m1 + te_m1 + tr_m2 + va_m2 + te_m2 + u_ev:
        if "ids" not in x:
            x["ids"] = text_ids(x["text"])
    for x in user_eval:
        if "ids" not in x:
            x["ids"] = text_ids(x["text"])
    for x in teacher_eval:
        if "ids" not in x:
            x["ids"] = text_ids(x["text"])
    # c5 仅评估
    c5 = [x for x in c5 if x.get("text")]
    for x in c5:
        x["ids"] = text_ids(x["text"])

    info = {
        "synthetic_train": len(tr_syn), "corpus_task": min(500, len(c_task)), "corpus_neg": len(c_other),
        "user_tasks": len(user_train), "user_clauses": len(user_clauses), "user_negs": len(user_negs),
        "feedback": len(fb), "val": len(va_syn), "test": len(te_syn), "corpus5_eval": len(c5),
        "m1_train_total": len(tr_m1), "m2_train_total": len(tr_m2), "user_eval_holdout": len(u_ev),
        "v4_doc_train": len(v4_train), "v4_doc_eval": len(v4_eval),
        "teacher_train_rows": len(t_tr_rows) + (len(t_ev_rows) if args.teacher_data == "all" else 0),
        "teacher_clauses": len(t_cl_rows), "teacher_negatives": len(t_ng_rows),
        "teacher_eval_holdout": len(teacher_eval), "teacher_all_training": args.teacher_data == "all",
    }
    return tr_m1, va_m1, te_m1, tr_m2, va_m2, te_m2, u_ev, user_eval, c5, info, teacher_eval


def main():
    global CFG
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=list(PROFILES.keys()), default="ultra")
    ap.add_argument("--drop", type=float, default=None)
    ap.add_argument("--drop2", type=float, default=None)
    ap.add_argument("--ls", type=float, default=None)
    ap.add_argument("--wd", type=float, default=None)
    ap.add_argument("--epochs1", type=int, default=None)
    ap.add_argument("--epochs2", type=int, default=None)
    ap.add_argument("--user-data", choices=["train", "all", "none"], default="train")
    ap.add_argument("--user-repeat", type=int, default=2)
    ap.add_argument("--teacher-data", choices=["train", "all", "none"], default="train")
    ap.add_argument("--teacher-repeat", type=int, default=2)
    ap.add_argument("--feedback", action="store_true", default=True)
    ap.add_argument("--no-feedback", dest="feedback", action="store_false")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    CFG = dict(PROFILES[args.profile])
    for k in ("drop", "drop2", "ls", "wd", "epochs1", "epochs2"):
        if getattr(args, k) is not None:
            CFG[k] = getattr(args, k)
    torch.manual_seed(BASE_SEED)
    np.random.seed(BASE_SEED)
    random.seed(BASE_SEED)
    print("PROFILE", args.profile, CFG, "tag", args.tag, flush=True)
    t0 = time.time()
    tr_m1, va_m1, te_m1, tr_m2, va_m2, te_m2, u_ev, user_eval, c5, info, teacher_eval = build_datasets(args)
    print("data", info, flush=True)

    m1 = train_m1(tr_m1, va_m1, epochs=CFG.get("epochs1", 12))
    acc, mf1, f1s = eval_m1(m1, te_m1)
    print("M1 TEST acc %.4f macroF1 %.4f" % (acc, mf1), dict(zip(LABELS, f1s)), flush=True)
    p5, probs5 = m1_preds(m1, c5)
    a5 = sum(int((0 if p == 0 else 1) == (0 if x["label"] == "task" else 1)) for p, x in zip(p5, c5)) / max(1, len(c5))
    print("M1 corpus5 task-agree %.4f" % a5, flush=True)

    m2 = train_m2(tr_m2, va_m2, epochs=CFG.get("epochs2", 12))
    sf1, tacc = eval_m2(m2, te_m2)
    pred_te = m2_preds(m2, te_m2)
    sf1d, sp, sr, per = span_metrics(te_m2, pred_te)
    print("M2 TEST spanF1 %.4f P %.4f R %.4f tokAcc %.4f per %s" % (sf1d, sp, sr, tacc, per), flush=True)

    torch.save({"m1": m1.state_dict(), "m2": m2.state_dict()}, os.path.join(HERE, "model_state.pt"))

    # ---- 量化（按行） ----
    q = {}
    q["m1_emb"] = qrows(m1.emb.weight.detach().numpy())
    q["m1_convs"] = []
    for c in m1.convs:
        qw, sw = qrows(c.weight.detach().numpy())
        qb, sb = qrows(c.bias.detach().numpy().reshape(-1, 1))
        q["m1_convs"].append((int(c.kernel_size[0]), qw, sw, qb.reshape(-1), sb))

    def qlin(lin):
        qw, sw = qrows(lin.weight.detach().numpy())
        qb, sb = qrows(lin.bias.detach().numpy().reshape(-1, 1))
        return qw, sw, qb.reshape(-1), sb

    q["m1_fc1"] = qlin(m1.fc1)
    q["m1_fc2"] = qlin(m1.fc2)
    q["m2_emb"] = qrows(m2.emb.weight.detach().numpy())
    q["m2_convs"] = []
    for c, dil in zip(m2.convs, CFG["dils"]):
        qw, sw = qrows(c.weight.detach().numpy())
        qb, sb = qrows(c.bias.detach().numpy().reshape(-1, 1))
        q["m2_convs"].append((int(c.kernel_size[0]), int(dil), qw, sw, qb.reshape(-1), sb))
    q["m2_fc"] = qlin(m2.fc)

    def m1_np(text):
        ids = text_ids(text)
        T = len(ids)
        if not T:
            return np.ones(len(LABELS), dtype=np.float32) / len(LABELS)
        E = dqrows(*q["m1_emb"])
        x = E[np.array(ids)].T
        outs = []
        for k, qw, sw, qb, sb in q["m1_convs"]:
            w = dqrows(qw, sw)
            b = qb * sb
            pad = k // 2
            xp = np.pad(x, ((0, 0), (pad, pad)))
            O = w.shape[0]
            y = np.zeros((O, T), dtype=np.float32)
            for t in range(T):
                y[:, t] = np.maximum(0, np.tensordot(w, xp[:, t:t + k], axes=([1, 2], [0, 1])) + b)
            outs.append(y.max(1))
            if CFG.get("pool") == "maxmean":
                outs.append(y.mean(1))
        z = np.concatenate(outs)
        w1, s1, b1, sb1 = q["m1_fc1"]
        z = np.maximum(0, (dqrows(w1, s1) @ z) + b1 * sb1)
        w2, s2, b2, sb2 = q["m1_fc2"]
        logits = (dqrows(w2, s2) @ z) + b2 * sb2
        e_ = np.exp(logits - logits.max())
        return e_ / e_.sum()

    def conv_np(x, lin, dil=1, k=3, relu=True):
        w, sw, qb, sb = lin
        w = dqrows(w, sw)
        b = qb * sb
        pad = ((k - 1) * dil) // 2
        xp = np.pad(x, ((0, 0), (pad, pad)))
        O = w.shape[0]
        T = x.shape[1]
        y = np.zeros((O, T), dtype=np.float32)
        for t in range(T):
            cols = np.stack([xp[:, t + dil * j] for j in range(k)], axis=1)
            y[:, t] = np.tensordot(w, cols, axes=([1, 2], [0, 1])) + b
        return np.maximum(0, y) if relu else y

    def m2_np(text):
        ids = text_ids(text)
        T = len(ids)
        if not T:
            return np.zeros((0, len(TAGS)), dtype=np.float32)
        x = dqrows(*q["m2_emb"])[np.array(ids)].T
        h = None
        for i, (k, dil, qw, sw, qb, sb) in enumerate(q["m2_convs"]):
            lin = (qw, sw, qb, sb)
            if i == 0:
                h = conv_np(x, lin, dil=dil, k=k, relu=True)
            else:
                raw = conv_np(h, lin, dil=dil, k=k, relu=False)
                if CFG.get("residual") and i == len(q["m2_convs"]) - 1:
                    raw = raw + h
                h = np.maximum(0, raw)
        w, sw, qb, sb = q["m2_fc"]
        return (dqrows(w, sw) @ h).T + qb * sb

    te_preds = []
    gold = [LABELS.index(x["label"]) for x in te_m1]
    for x in te_m1:
        p = m1_np(x["text"])
        te_preds.append(int(p.argmax()))
    qacc = sum(int(a == b) for a, b in zip(te_preds, gold)) / len(gold)
    qf1 = macro_f1(te_preds, gold)
    pred_tags = []
    for x in te_m2:
        lg = m2_np(x["text"]).tolist()
        ids = viterbi(lg)
        pred_tags.append([TAGS[j] for j in ids])
    qsf1, qpre, qrec, qper = span_metrics(te_m2, pred_tags)
    qtok = sum(sum(int(a == b) for a, b in zip(x["tags"], pt)) for x, pt in zip(te_m2, pred_tags)) / sum(len(x["tags"]) for x in te_m2)
    c5m2 = [x for x in c5 if x.get("tags")]
    c5_pred = []
    for x in c5m2:
        lg = m2_np(x["text"]).tolist()
        ids = viterbi(lg)
        c5_pred.append([TAGS[j] for j in ids])
    c5_f1 = span_metrics(c5m2, c5_pred)[0] if c5m2 else 0
    print("QUANT M1 acc %.4f macroF1 %.4f | M2 spanF1 %.4f tokAcc %.4f per %s | M2 corpus5 pseudo spanF1 %.4f" % (qacc, sum(qf1) / len(qf1), qsf1, qtok, qper, c5_f1), flush=True)
    p5q = [int(m1_np(x["text"]).argmax()) for x in c5]
    a5q = sum(int((0 if p == 0 else 1) == (0 if x["label"] == "task" else 1)) for p, x in zip(p5q, c5)) / max(1, len(c5))

    # 用户留出集指标（量化后）
    user_eval_metrics = None
    if u_ev:
        ev_pred = []
        ev_probs = []
        for x in u_ev:
            p = m1_np(x["text"])
            ev_probs.append(p)
            ev_pred.append(int(p.argmax()))
        g_task = [LABELS.index("task")] * len(u_ev)
        ev_acc = sum(int(p == g_task[0]) for p in ev_pred) / len(u_ev)
        pTask = [float(p[LABELS.index("task")]) for p in ev_probs]
        ev_high = sum(1 for p in pTask if p >= 0.85) / len(u_ev)
        ev_mid = sum(1 for p in pTask if p >= 0.5) / len(u_ev)
        ev_tags = []
        for x in u_ev:
            lg = m2_np(x["text"]).tolist()
            ids = viterbi(lg)
            ev_tags.append([TAGS[j] for j in ids])
        ev_span_f1, ev_pre, ev_rec, ev_per = span_metrics(u_ev, ev_tags)
        ev_tok = sum(sum(int(a == b) for a, b in zip(x["tags"], pt)) for x, pt in zip(u_ev, ev_tags)) / sum(len(x["tags"]) for x in u_ev)
        user_eval_metrics = {
            "n": len(u_ev), "m1_task_acc": round(ev_acc, 4), "m1_ptask_mean": round(sum(pTask) / len(pTask), 4),
            "m1_high_conf_rate": round(ev_high, 4), "m1_mid_conf_rate": round(ev_mid, 4),
            "m2_span_f1": round(ev_span_f1, 4), "m2_precision": round(ev_pre, 4), "m2_recall": round(ev_rec, 4),
            "m2_token_acc": round(ev_tok, 4), "m2_per_slot_f1": ev_per,
        }
        print("USER_HOLDOUT", json.dumps(user_eval_metrics, ensure_ascii=False), flush=True)

    # 教师工作专项留出集（200 条）：量化后指标
    teacher_eval_metrics = None
    if teacher_eval:
        t_pred, t_probs = [], []
        for x in teacher_eval:
            p = m1_np(x["text"])
            t_probs.append(p)
            t_pred.append(int(p.argmax()))
        t_pTask = [float(p[LABELS.index("task")]) for p in t_probs]
        t_task = sum(1 for p in t_pred if p == LABELS.index("task")) / len(teacher_eval)
        t_high = sum(1 for p in t_pTask if p >= 0.85) / len(teacher_eval)
        t_mid = sum(1 for p in t_pTask if p >= 0.5) / len(teacher_eval)
        t_tags = []
        for x in teacher_eval:
            lg = m2_np(x["text"]).tolist()
            ids = viterbi(lg)
            t_tags.append([TAGS[j] for j in ids])
        t_f1, t_pre, t_rec, t_per = span_metrics(teacher_eval, t_tags)
        t_tok = sum(sum(int(a == b) for a, b in zip(x["tags"], pt)) for x, pt in zip(teacher_eval, t_tags)) / sum(len(x["tags"]) for x in teacher_eval)
        teacher_eval_metrics = {
            "n": len(teacher_eval), "holdout": args.teacher_data == "train",
            "m1_task_rate": round(t_task, 4), "m1_ptask_mean": round(sum(t_pTask) / len(t_pTask), 4),
            "m1_high_conf_rate": round(t_high, 4), "m1_mid_conf_rate": round(t_mid, 4),
            "m2_span_f1": round(t_f1, 4), "m2_precision": round(t_pre, 4), "m2_recall": round(t_rec, 4),
            "m2_token_acc": round(t_tok, 4), "per_slot_f1": t_per,
        }
        print("TEACHER_EVAL", json.dumps(teacher_eval_metrics, ensure_ascii=False), flush=True)

    # V4 文档级 OOD 指标（量化后）：动作句/校方后续/金额条款/责任人行动项
    v4_metrics = None
    v4_eval = read_jsonl(os.path.join(DATA, "v4_eval.jsonl"))
    if v4_eval:
        v4_pred = []
        v4_probs = []
        for x in v4_eval:
            p = m1_np(x["text"])
            v4_probs.append(p)
            v4_pred.append(int(p.argmax()))
        v4_gold = [LABELS.index(x["label"]) for x in v4_eval]
        v4_acc = sum(int(a == b) for a, b in zip(v4_pred, v4_gold)) / len(v4_eval)
        v4_f1 = macro_f1(v4_pred, v4_gold)
        # 可执行性：task vs 非 task 二分类
        v4_bin = [int((p.argmax() == 0)) for p in v4_probs]
        v4_gbin = [int(g == 0) for g in v4_gold]
        tp = sum(1 for a, b in zip(v4_bin, v4_gbin) if a and b)
        fp = sum(1 for a, b in zip(v4_bin, v4_gbin) if a and not b)
        fn = sum(1 for a, b in zip(v4_bin, v4_gbin) if not a and b)
        v4_pre = tp / (tp + fp) if tp + fp else 0
        v4_rec = tp / (tp + fn) if tp + fn else 0
        v4_bf1 = 2 * v4_pre * v4_rec / (v4_pre + v4_rec) if v4_pre + v4_rec else 0
        v4_tags = []
        for x in v4_eval:
            lg = m2_np(x["text"]).tolist()
            ids = viterbi(lg)
            v4_tags.append([TAGS[j] for j in ids])
        v4_sf1, v4_pre2, v4_rec2, v4_per = span_metrics(v4_eval, v4_tags)
        v4_metrics = {"n": len(v4_eval), "m1_acc": round(v4_acc, 4), "m1_macro_f1": round(sum(v4_f1) / len(v4_f1), 4),
                      "exec_bin_f1": round(v4_bf1, 4), "exec_precision": round(v4_pre, 4), "exec_recall": round(v4_rec, 4),
                      "m2_span_f1": round(v4_sf1, 4), "per_slot_f1": v4_per}
        print("V4_EVAL", json.dumps(v4_metrics, ensure_ascii=False), flush=True)

    # fixtures：合成测试 60 条 + 用户留出/训练中抽样 40 条（校验 JS/Python 完全一致）
    fixtures = []
    rng = random.Random(5)
    idxs = rng.sample(range(len(te_m1)), min(60, len(te_m1)))
    for i in idxs:
        x = te_m1[i]
        p = m1_np(x["text"])
        lg = m2_np(x["text"]).tolist()
        ids = viterbi(lg) if lg else []
        fixtures.append({"text": x["text"], "label": x["label"], "expLabel": LABELS[int(p.argmax())],
                         "probs": [round(float(v), 6) for v in p],
                         "expTags": [TAGS[j] for j in ids], "goldTags": x["tags"]})
    if user_eval:
        for x in rng.sample(user_eval, min(40, len(user_eval))):
            p = m1_np(x["text"])
            lg = m2_np(x["text"]).tolist()
            ids = viterbi(lg)
            fixtures.append({"text": x["text"], "label": "task", "expLabel": LABELS[int(p.argmax())],
                             "probs": [round(float(v), 6) for v in p],
                             "expTags": [TAGS[j] for j in ids], "goldTags": x["tags"]})
    if teacher_eval:
        for x in rng.sample(teacher_eval, min(30, len(teacher_eval))):
            p = m1_np(x["text"])
            lg = m2_np(x["text"]).tolist()
            ids = viterbi(lg)
            fixtures.append({"text": x["text"], "label": "task", "expLabel": LABELS[int(p.argmax())],
                             "probs": [round(float(v), 6) for v in p],
                             "expTags": [TAGS[j] for j in ids], "goldTags": x["tags"]})
    json.dump(fixtures, open(os.path.join(HERE, "model_fixtures.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # npz 保存（按行量化）
    arr = {}

    def put(nm, qq, s):
        arr[nm + "_q"] = qq
        arr[nm + "_s"] = s

    put("m1_emb", *q["m1_emb"])
    for i, (k, qw, sw, qb, sb) in enumerate(q["m1_convs"]):
        put("m1_c%d" % i, qw, sw)
        put("m1_cb%d" % i, qb, sb)
    put("m1_fc1", q["m1_fc1"][0], q["m1_fc1"][1])
    put("m1_fc1b", q["m1_fc1"][2], q["m1_fc1"][3])
    put("m1_fc2", q["m1_fc2"][0], q["m1_fc2"][1])
    put("m1_fc2b", q["m1_fc2"][2], q["m1_fc2"][3])
    put("m2_emb", *q["m2_emb"])
    for i, (k, dil, qw, sw, qb, sb) in enumerate(q["m2_convs"]):
        put("m2_c%d" % (i + 1), qw, sw)
        put("m2_c%db" % (i + 1), qb, sb)
    put("m2_fc", q["m2_fc"][0], q["m2_fc"][1])
    put("m2_fcb", q["m2_fc"][2], q["m2_fc"][3])
    np.savez(os.path.join(HERE, "model_raw.npz"), **arr)

    total_weights = int(sum(a.size for k, a in arr.items() if k.endswith("_q")))
    total_params = int(total_weights + sum(x.numel() for n, x in m1.named_parameters() if "bias" in n) + sum(x.numel() for n, x in m2.named_parameters() if "bias" in n))
    metrics = {
        "model": CFG["version"], "profile": args.profile, "tag": args.tag, "config": CFG,
        "seed": BASE_SEED, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "vocab": VOCAB, "unk_rows": UNK_ROWS, "vocab_size": len(VOCAB), "emb_rows": EMB_ROWS,
        "arch": {
            "m1_convs": [[1, CFG["ch1"]], [3, CFG["ch1"]], [5, CFG["ch1"]]],
            "m1_pool": CFG.get("pool", "max"),
            "m2_convs": [[3, d] for d in CFG["dils"]],
            "m2_residual": bool(CFG.get("residual")),
        },
        "data": info,
        "m1": {"synthetic_test_acc": round(qacc, 4), "synthetic_test_macro_f1": round(sum(qf1) / len(qf1), 4),
               "per_class_f1": dict(zip(LABELS, qf1)), "corpus5_task_agreement": round(a5q, 4), "quantized": True},
        "m2": {"synthetic_test_span_f1": round(qsf1, 4), "span_precision": round(qpre, 4), "span_recall": round(qrec, 4),
               "per_slot_f1": qper, "token_acc": round(qtok, 4), "quantized": True},
        "user_eval": user_eval_metrics,
        "teacher_eval": teacher_eval_metrics,
        "v4_doc_eval": v4_metrics,
        "user_all_training": args.user_data == "all",
        "teacher_all_training": args.teacher_data == "all",
        "params": total_params,
        "weight_params": total_weights,
        "quant_bytes": int(sum(a.tobytes().__len__() for k, a in arr.items() if k.endswith("_q"))),
        "fixtures": len(fixtures),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    json.dump(metrics, open(os.path.join(HERE, "model_metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("params", total_params, "(weights %d, budget 1,000,000)" % total_weights, "elapsed %.1fs" % (time.time() - t0), flush=True)
    print(json.dumps({k: v for k, v in metrics.items() if k not in ("vocab", "config")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
