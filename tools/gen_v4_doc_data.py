# -*- coding: utf-8 -*-
"""生成 V4 文档级训练/评测数据（合成模板，无任何开源语料/代码复制）。

覆盖文档级真实难点：
  - 通知正文里的行动要求（task）
  - 奖励对象/办法/金额/证书/名额等政策条款（info）
  - 校方后续安排：学校将于…公示/公布/表彰（info）
  - 会议纪要里的责任人行动项（task）
  - 寒暄、引子、接龙、收到请回复（chat/info）
每个样本 {text, label, spans, tags, family}；标签空间与 argus-mini-0.4 一致（8 意图 + 9 BIO）。
用法：python3 tools/gen_v4_doc_data.py
"""
import json, os, random, re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

DATES = [
    "12月28日", "12月31日", "1月5日", "1月15日", "2月1日", "3月8日", "24日-28日", "本周内", "月底前",
    "下周三", "周五", "明天", "后天", "今天下午", "本周五", "下周一", "1月10日", "10月19日", "4月30日",
]
ACTIONS = [
    ("上报", "运动会报名表"), ("提交", "教研计划"), ("上交", "班级材料"), ("报送", "学生名单"), ("完成", "课后服务选课"),
    ("准备", "发言材料"), ("整理", "家长反馈"), ("统计", "报名人数"), ("填写", "学籍信息表"), ("上传", "活动照片"),
    ("领取", "教材教辅"), ("打印", "签到表"), ("收集", "回执单"), ("核对", "学生信息"), ("提交", "教学反思"),
    ("上报", "申请学生情况"), ("提交", "工作总结"), ("完成", "安全平台学习"), ("参加", "教研活动"), ("召开", "家长会"),
]
OBJECTS = ["报名表", "教研计划", "班级材料", "学生名单", "课后服务选课", "发言材料", "家长反馈", "报名人数", "学籍信息表",
           "活动照片", "教材教辅", "签到表", "回执单", "学生信息", "教学反思", "总结", "安全平台学习", "家长会", "班会"]
PEOPLE = ["张三", "李四", "王五", "赵六", "陈静", "刘洋", "周敏", "吴磊", "孙婷", "郑凯", "冯雪", "何平"]
FOLLOW_VERBS = ["公布名单", "公示", "张榜公示", "表彰", "颁奖", "通报", "审核", "汇总", "统一安排", "发布通知"]
SCHOOLS = ["学校", "校方", "教务处", "德育处", "教导处", "区教育局"]
POLICY_LABELS = ["奖励对象", "奖励办法", "奖励标准", "评选条件", "申报材料", "注意事项", "评审程序", "名额分配", "经费来源", "其他事项"]
POLICY_BODIES = [
    "公办义务教育阶段学校中品学兼优或在某一方面有突出表现的家庭困难学生",
    "获奖学生每人按300元标准发放奖学金，并颁发荣誉证书",
    "每班推荐1名候选人，经年级组审核后报学校评审",
    "申报材料须真实有效，逾期不再受理",
    "学校将张榜公示并利用学期结业式颁奖表彰",
    "评选名额共10名，按年级分配推荐名额",
    "评审小组对照评选标准进行综合评定",
    "各班主任要高度重视，认真做好推荐工作",
]
PREAMBLES = ["各位班主任", "各位老师", "各位家长", "全体教师", "各班班主任", "各位同学"]
CHATS = ["收到请回复", "谢谢配合", "好的", "收到", "辛苦了", "各位老师好", "明天见", "麻烦大家了", "请知悉", "特此通知",
         "好的，收到", "收到，谢谢老师", "辛苦了，谢谢大家", "明白", "没问题", "好的谢谢", "了解", "可以",
         "嗯嗯好的", "谢谢各位老师配合", "大家辛苦了", "早上好", "晚安", "谢谢", "好的没问题", "收到收到", "明白啦"]


def tag_text(text, spans):
    tags = ["O"] * len(text)
    for kind, sub in spans:
        start = 0
        while True:
            i = text.find(sub, start)
            if i < 0:
                break
            for k in range(i, i + len(sub)):
                if tags[k] == "O":
                    tags[k] = ("B-" if k == i else "I-") + kind
            start = i + len(sub)
            break
    return tags


def sample_action(rng, variant):
    who = "请" + rng.choice(["班主任", "各位班主任", "老师", "各班班主任", "任课教师"]) if variant % 3 else "请"
    date = rng.choice(DATES)
    verb, obj = rng.choice(ACTIONS)
    tail = rng.choice(["", "，逾期不报", "，谢谢配合", "。", "，学校将张榜公示"])
    if variant % 4 == 0:
        text = "%s于%s前%s%s%s" % (who, date, verb, obj, tail)
    elif variant % 4 == 1:
        text = "%s前%s%s" % (date, verb, obj)
    elif variant % 4 == 2:
        text = "%s%s，请于%s前完成" % (verb, obj, date)
    else:
        text = "务必于%s前%s%s" % (date, verb, obj)
    spans = []
    if date in text:
        spans.append(("DATE", date))
    if verb + obj in text:
        spans.append(("CORE", verb + obj))
    elif obj in text:
        spans.append(("CORE", obj))
    return {"text": text, "label": "task", "spans": [[k, text.find(s), text.find(s) + len(s)] for k, s in spans],
            "tags": tag_text(text, spans), "family": "v4_action"}


def sample_policy(rng):
    label = rng.choice(POLICY_LABELS)
    body = rng.choice(POLICY_BODIES)
    fmt = rng.choice(["%s：%s", "%s：%s。", "%s %s"])
    text = fmt % (label, body)
    return {"text": text, "label": "info", "spans": [], "tags": tag_text(text, []), "family": "v4_policy"}


def sample_amount(rng):
    n = rng.choice(["200", "300", "500", "800", "1000"])
    text = rng.choice([
        "获奖学生每人按%s元标准发放奖学金，并颁发荣誉证书" % n,
        "每人按%s元标准发放，颁发荣誉证书" % n,
        "评选%s名，每人奖励%s元" % (rng.choice(["5", "10", "20"]), n),
        "对获奖学生颁发荣誉证书并给予%d元奖励" % int(n),
    ])
    return {"text": text, "label": "info", "spans": [], "tags": tag_text(text, []), "family": "v4_amount"}


def sample_followup(rng):
    school = rng.choice(SCHOOLS)
    verb = rng.choice(FOLLOW_VERBS)
    when = rng.choice(DATES)
    text = rng.choice([
        "%s将于%s%s" % (school, when, verb),
        "%s%s%s" % (school, when, verb),
        "%s将%s，并利用学期结业式对获奖学生进行颁奖" % (school, verb),
        "%s会统一%s" % (school, verb),
    ])
    return {"text": text, "label": "info", "spans": [], "tags": tag_text(text, []), "family": "v4_followup"}


def sample_meeting(rng):
    p = rng.choice(PEOPLE)
    verb, obj = rng.choice(ACTIONS)
    when = rng.choice(["周三前", "周五前", "下周一前", "本周内", "月底前", ""])
    text = "%s负责%s%s%s" % (p, when, verb, obj) if rng.random() < 0.5 else "%s%s%s%s" % (p, when, verb, obj)
    spans = []
    core = verb + obj
    if core in text:
        spans.append(("CORE", core))
    if when and when in text:
        spans.append(("DATE", when))
    return {"text": text, "label": "task", "spans": [[k, text.find(s), text.find(s) + len(s)] for k, s in spans],
            "tags": tag_text(text, spans), "family": "v4_meeting"}


def sample_chat(rng):
    text = rng.choice(PREAMBLES + CHATS)
    if rng.random() < 0.45:
        text = text + rng.choice(["！", "。", "～", "呀", "啦", "哦"])
    lab = "chat" if (text in ("好的", "收到", "辛苦了", "明天见", "谢谢配合", "明白", "没问题", "了解", "可以", "谢谢") or text.startswith(("好的", "收到", "嗯嗯", "谢谢", "早安", "晚安", "明白"))) else "info"
    return {"text": text, "label": lab, "spans": [], "tags": tag_text(text, []), "family": "v4_chat"}


def sample_preamble(rng):
    text = rng.choice(["本周工作安排如下", "现将有关事项通知如下", "具体要求如下", "具体安排如下", "请各位老师注意",
                       "2026年度“夕阳情”奖学金开始申请发放了", "根据上级通知要求，现将有关工作通知如下",
                       "接学校通知，现将活动安排通知如下", "请各班主任认真阅读以下内容", "各位班主任，本周有项工作请留意",
                       "根据区教育局要求，现将评选工作通知如下", "本周工作安排：", "有关事项通知如下："])
    return {"text": text, "label": "info", "spans": [], "tags": tag_text(text, []), "family": "v4_preamble"}


def sample_jielong(rng):
    text = rng.choice(["接龙：1.王老师 2.李老师 3.陈老师", "要去的直接接在后面", "请各班接龙报名", "收到请回复，谢谢配合"])
    return {"text": text, "label": "info", "spans": [], "tags": tag_text(text, []), "family": "v4_jielong"}


def sample_question(rng):
    text = rng.choice(["下周三下午几点开会？", "明天要不要带教案？", "这个活动需要家长参加吗", "周五之前能交吗",
                       "下周几交材料？", "需要准备什么材料？", "家长会几点开始？", "这个通知收到了吗", "明天几点集合",
                       "要不要穿校服？", "表格填好了吗？", "这次是谁负责？", "活动改到周四了吗", "还需要报名吗？",
                       "教研活动在哪里开？", "截止时间是周五吗"])
    return {"text": text, "label": "question", "spans": [], "tags": tag_text(text, []), "family": "v4_question"}


FUNCS = [sample_policy, sample_amount, sample_followup, sample_meeting, sample_chat, sample_preamble, sample_jielong, sample_question]


def build(n, seed, out_name):
    rng = random.Random(seed)
    rows = []
    seen = set()
    i = 0
    weights = [(sample_action, 0.34), (sample_policy, 0.09), (sample_amount, 0.06), (sample_followup, 0.10),
               (sample_meeting, 0.14), (sample_chat, 0.11), (sample_preamble, 0.05), (sample_jielong, 0.05),
               (sample_question, 0.06)]
    while len(rows) < n:
        r = rng.random()
        acc = 0.0
        fn = None
        for f, w in weights:
            acc += w
            if r <= acc:
                fn = f
                break
        if fn is sample_action:
            x = sample_action(rng, i)
        else:
            x = fn(rng)
        if x["text"] in seen:
            continue
        seen.add(x["text"])
        rows.append(x)
        i += 1
    with open(os.path.join(DATA, out_name), "w", encoding="utf-8") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(out_name, len(rows))


if __name__ == "__main__":
    build(2600, 4242, "v4_train.jsonl")
    build(420, 9999, "v4_eval.jsonl")
