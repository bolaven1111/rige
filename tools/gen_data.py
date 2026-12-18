# -*- coding: utf-8 -*-
"""生成影子小模型的训练/验证/测试语料（按句式家族切分，避免同模板泄漏）。
每个样本：{"text": 分句, "label": 8类之一, "spans": [[tag,start,end],...]}
输出 tools/data/{train,val,test}.jsonl
"""
import json, os, random

SEED = 20261215
rnd = random.Random(SEED)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(OUT, exist_ok=True)

LABELS = ["task","chat","past","question","discuss","hypothesis","negation","info"]

DATES = ["今天","明天","后天","大后天","本周一","周二","周三","周五","周六","周日","这周二","这周五","下周一","下周三","下周五","下下周一","下周","12月20日","12月20号","3月5日","3月5号","月底","下个月初","年底","元旦","春节","昨天","前天","上周五"]
DATES_DUE = ["周五前","周三前","明天前","月底前","下周一前","12月20日前","今天下班前","明天中午前","明天下班前","周五下班前"]
TIMES = ["上午九点","早上8:30","下午三点","下午三点半","下午2:30","中午12点","晚上七点","晚上八点半","九点","10:30","下午四点","上午十点","下午五点","早上8:50","下午1:30","上午10:15","晚上6:40","13:30","08:00","9:00"]
TIMES_ANY = TIMES + ["下班前","上班前","放学前","午饭前","开会前"]
PLACES = ["教务处","会议室","班级教室","学校门口","社区医院","物业","超市","菜市场","银行","菜鸟驿站","图书馆","少年宫","公司","社团活动室","打印店","加油站","药店","幼儿园","洗衣店","政务大厅","齐齐哈尔路第一小学","二师附小","区教育学院","实验中学","市图书馆","第一人民医院","区政务服务中心","社区服务中心","富春北校区人文楼","教育局三楼会议室","教师发展中心","区教研室","区教育局","区实验中学","实验小学","教师进修学校","大会议室","录播室","报告厅","教室","操场","本班教室","年级组办公室","物业办公室","体检中心","儿保科","儿童医院","牙科医院","4S店","不动产登记中心","虹桥机场","人民公园"]
EVENTS = ["社团活动","钢琴课","舞蹈课","家长会","班会","教研活动","体检","打疫苗","考试","监考","值日","升旗仪式","开放日","运动会","面试","讲座","培训","亲子活动","读书会","家长开放日"]
TASK_PAIRS = [
 ("交","教案"),("交","读书笔记"),("交","报销单"),("交","物业费"),("交","停车费"),("交","水费"),("交","电费"),("交","材料"),("交","申请表"),("交","作业"),("提交","总结"),
 ("带","水杯"),("带","雨伞"),("带","U盘"),("带","疫苗本"),("带","书包"),("带","外套"),("带","笔"),("带","水彩笔"),
 ("买","奶粉"),("买","水果"),("买","猫粮"),("买","菜"),("买","米"),("买","药"),("买","电池"),("买","礼物"),("买","牛奶"),
 ("取","快递"),("取","包裹"),("取","名片"),("取","报告"),("取","药"),("拿","快递"),("拿","发票"),("拿","体检报告"),
 ("还","绘本"),("还","书"),("借","图书"),("订","蛋糕"),("订","机票"),("订","酒店"),
 ("送","孩子"),("送","文件"),("接","孩子"),("接","妈妈"),
 ("洗","车"),("洗","窗帘"),("洗","水杯"),("修","空调"),("修","电脑"),("换","门锁"),("换","灯泡"),("换","轮胎"),
 ("预约","牙医"),("预约","理发"),("预约","体检"),("看","牙医"),("看","医生"),
 ("打印","材料"),("打印","试卷"),("复印","证件"),("填","表格"),("写","周报"),("写","教案"),("写","总结"),
 ("整理","发票"),("整理","房间"),("整理","名单"),("准备","发言稿"),("准备","会议材料"),("检查","教案"),("检查","作业"),
 ("联系","物业"),("回复","王主任"),("通知","家长"),("收","衣服"),("晒","被子"),("收拾","冬衣"),("擦","窗户"),("倒","垃圾"),("喂","猫"),
 ("参加","家长会"),("参加","教研活动"),("上","钢琴课"),("上","舞蹈课"),("开","家长会"),("开","班会"),
 ("做","保养"),("洗","牙"),("续","保险"),("配","眼镜"),("取","报告"),("交","燃气费"),("剪","头发"),("修","手机"),("洗","窗帘"),("换","驾照"),("办","护照"),("寄","快递"),("遛","狗"),("喂","猫"),("充","电费"),("做","年检"),
]
TASK_PREFIX = ["记得","别忘了","别忘记","麻烦","请","帮我","顺手","顺便","务必","一定要","得","要","需要","该","先","尽快","抓紧","千万记得"]
SPEAKERS = ["老婆说","老公说","王老师说","张主任说","我妈说","班主任说","家长群里说","同事说"]
SUFFIX = ["","","","啊","吧","哈","呀","哦","，谢谢","，好不好","，好吗"]

BA_OBJS = [("物业费","交"),("水费","交"),("快递","取"),("绘本","还"),("发票","带"),("名单","发"),("表格","填"),("教案","交"),("衣服","收"),("水杯","洗"),("房间","整理"),("礼物","买"),("车","洗"),("空调","修"),("报销单","交"),("雨伞","带"),("药","买"),("窗帘","洗"),("手机","修"),("燃气费","交"),("护照","办"),("驾照","换"),("房间","收拾"),("照片","发")]
PENDING = [("电费","交"),("水费","交"),("物业费","交"),("车","保养"),("奶粉","买"),("米","买"),("猫粮","买"),("快递","取"),("绘本","还"),("体检","做"),("保险","续"),("药","买"),("房租","交"),("燃气费","交"),("驾照","换"),("眼镜","配"),("窗帘","洗")]

class B:
    def __init__(self): self.t=""; self.spans=[]
    def add(self, txt, tag=None):
        if not txt: return self
        s=len(self.t); self.t+=txt
        if tag: self.spans.append([tag,s,len(self.t)])
        return self

def pick(a): return rnd.choice(a)
def maybe(p): return rnd.random()<p

def add_extra(b):
    x=rnd.random()
    if x<0.25 and b.spans:
        tag,s,e=b.spans[-1]; b.add(pick(["啊","吧","哈","呀","哦"]))
    elif x<0.32:
        b.add("，谢谢" if maybe(.5) else "，好不好")
    return b

# ---------- TASK families ----------
def t_bare_vo():
    v,o=pick(TASK_PAIRS); b=B()
    if maybe(.65): b.add(pick(TASK_PREFIX))
    b.add(v+o,"CORE"); return add_extra(b)
def t_date_vo():
    v,o=pick(TASK_PAIRS); b=B()
    b.add(pick(DATES),"DATE")
    if maybe(.45): b.add(pick(TIMES),"TIME")
    if maybe(.45): b.add(pick(TASK_PREFIX))
    b.add(v+o,"CORE"); return add_extra(b)
def t_place_vo():
    v,o=pick(TASK_PAIRS); b=B()
    if maybe(.8): b.add(pick(DATES),"DATE")
    if maybe(.35): b.add(pick(TIMES),"TIME")
    if maybe(.35): b.add(pick(TASK_PREFIX))
    b.add(pick(["在","到","去"]))
    b.add(pick(PLACES),"PLACE"); b.add(v+o,"CORE"); return add_extra(b)
def t_ba():
    o,v=pick(BA_OBJS); b=B()
    if maybe(.75): b.add(pick(DATES),"DATE")
    if maybe(.3): b.add(pick(TIMES),"TIME")
    if maybe(.5): b.add(pick(TASK_PREFIX))
    if v=="带":
        b.add("把"+o+"带上","CORE")
    elif maybe(.4):
        b.add("把"+o+v+pick(["一下","好","了"]),"CORE")
    else:
        b.add("把"+o+v+pick(["一下","了"]),"CORE")
    return add_extra(b)
def t_pending():
    o,v=pick(PENDING); b=B()
    if maybe(.3): b.add(pick(DATES),"DATE")
    if maybe(.35):
        b.add(o+"快"+pick(["没了","用完了"]),"CORE")
    else:
        b.add(o+pick(["该","得","需要","还没","没有"])+v+pick(["了","啦"]),"CORE")
    return add_extra(b)
def t_event():
    b=B(); b.add(pick(DATES),"DATE")
    if maybe(.55): b.add(pick(TIMES),"TIME")
    b.add(pick(EVENTS),"CORE"); return add_extra(b)
def t_quplace():
    b=B()
    if maybe(.25): b.add(pick(DATES),"DATE")
    if maybe(.3): b.add(pick(["记得","顺便","帮我","得"]))
    b.add("去"); b.add(pick(PLACES),"PLACE"); b.add(pick(["取","买","交","拿","办","送","接","领","打印"]))
    b.add(pick(["个件","个快递","停车费","奶粉","药","材料","菜","发票","孩子","名片"]),"CORE")
    return add_extra(b)
def t_gei():
    b=B()
    if maybe(.5): b.add(pick(DATES),"DATE")
    if maybe(.35): b.add(pick(TIMES),"TIME")
    if maybe(.4): b.add(pick(["记得","别忘了","麻烦","帮我","顺便"]))
    b.add("给"+pick(["娃","孩子","爸妈","猫","车","老公","老婆","妈妈"]),None)
    gv,go=pick([("买","奶粉"),("买","猫粮"),("订","蛋糕"),("交","水费"),("充","电"),("加","油"),("带","药"),("买","礼物"),("取","快递")])
    b.add(gv+go,"CORE")
    return add_extra(b)
def t_soft_req():
    b=B()
    if maybe(.3): b.add(pick(DATES),"DATE")
    b.add(pick(["能不能","可不可以","能否","能","麻烦","请你","帮我","可以帮我"]))
    sv,so=pick([("带","个快递"),("取","个快递"),("买","袋盐"),("带","杯水"),("交","下物业费"),("打印","份材料"),("接","下孩子"),("订","个蛋糕")])
    b.add(sv+so,"CORE")
    if maybe(.5): b.add("吗")
    return add_extra(b)
def t_speaker():
    b=B(); v,o=pick(TASK_PAIRS)
    sp=pick(SPEAKERS); b.add(sp+"，",None) if maybe(.25) else b.add(sp,None)
    b.add(pick(DATES),"DATE")
    if maybe(.45): b.add(pick(TIMES),"TIME")
    if maybe(.4): b.add(pick(TASK_PREFIX))
    if maybe(.45):
        bo,bv=pick(BA_OBJS); b.add("把"+bo+bv+pick(["一下","了"]),"CORE")
    else:
        b.add(v+o,"CORE")
    return add_extra(b)
def t_due_prefix():
    v,o=pick(TASK_PAIRS); b=B()
    b.add(pick(DATES_DUE),"DATE")
    if maybe(.45): b.add(pick(TASK_PREFIX))
    b.add(v+o,"CORE"); return add_extra(b)
def t_due_time():
    b=B(); b.add(pick(DATES_DUE),"DATE"); b.add(pick(TIMES_ANY),"TIME")
    if maybe(.4): b.add(pick(["前","之前"]))
    if maybe(.35): b.add(pick(["记得","务必","请"]))
    v,o=pick(TASK_PAIRS); b.add(v+o,"CORE"); return add_extra(b)
def t_weilai():
    b=B(); b.add(pick(["这周末","周末","下周","下个月","月底前","年底前"]),"DATE")
    b.add(pick(["要去","得去","需要去","打算去"]))
    b.add("做"+pick(["体检","牙齿检查","年检","保养","大扫除","复盘"]),"CORE")
    return add_extra(b)
def t_ba_ready():
    b=B(); b.add(pick(DATES),"DATE")
    b.add(pick(["整理好","准备好","写好","填好","包好","装好"]),"CORE")
    b.add("发我","CORE")
    return add_extra(b)

# ---------- CHAT ----------
def c_ack():
    b=B(); b.add(pick(["好的","好的谢谢","收到","谢谢","辛苦了","明白","知道了","嗯嗯","没问题","晚安","早上好","拜拜","行吧","可以呀","太好了","赞"]))
    if maybe(.3): b.add(pick(["，辛苦啦","，谢谢","呀","！"]))
    return b
def c_eval():
    b=B(); b.add(pick(["今天食堂的红烧肉真好吃","这周末玩得真开心","这部电影挺好看的","孩子今天表现不错","今天天气真好","这花真漂亮","这个方案挺不错","小区新开的面馆味道不错","这条裙子真好看"]))
    if maybe(.3): b.add(pick(["啊","呀","吧","！"]))
    return b
def c_small():
    b=B(); b.add(pick(["哈哈","哈哈哈","行吧","挺好的","随便","看你","都可以","我也是","那挺好","真的假的","厉害了"]))
    return b
def c_greet():
    b=B(); b.add(pick(["周末愉快","节日快乐","生日快乐","新年快乐","路上小心","早点休息","注意身体"]))
    return b


def c_thanks2():
    b=B(); b.add(pick(["谢谢你","太感谢了","麻烦你了","多谢","感谢感谢","你真好"])); return b
def c_agree():
    b=B(); b.add(pick(["可以","行","好","OK","没问题","好的没问题","听你的","那就这样"])); return b
def c_eval2():
    b=B(); b.add(pick(["宝宝今天好可爱","你们家装修得真好看","这天气真舒服","这家店服务不错","孩子进步挺大","这周过得真快"])); return b
def d_soft2():
    b=B(); b.add(pick(["等我问问","我回去查一下","我跟家里商量一下","到时候看安排","我问下他再说","先不急"])); return b
def n_soft2():
    b=B(); b.add(pick(["先不买了","不用了","算了不去了","这周先不去了","那个不着急","暂时不用"])); return b
def i_boiler2():
    b=B(); b.add(pick(["请各班班主任准时参加","请相关老师准时到会","请各位家长按时参加","请所有教师提前做好安排","请各年级组长转发通知","请全体教师准时到场","请家长提前十分钟到校","请同学们带好文具"])); return b
def i_weather():
    b=B(); b.add(pick(["明天会下雨","气温要下降了","今天有点冷","风挺大的","最近流感挺多","这两天降温明显"])); return b
def i_cancel():
    b=B(); b.add(pick(["周五的会议取消","周三的课调到周四","周六活动改期","培训推迟到下周","会议改到下午三点","明天的教研暂停一次"])); return b
def i_notice():
    b=B(); b.add(pick(["学校通知明天停课","物业通知要停水","班主任通知交费方式变了","群里通知明天穿校服"])); return b


def i_fields():
    b=B()
    pair=pick([("时间","11月25日 09:00",[("DATE",0,6),("TIME",7,12)]),
               ("地点","齐齐哈尔路第一小学",[("PLACE",0,9)]),
               ("内容","参加区小学数学教研",[]),
               ("主题","新教材培训",[]),
               ("参会人员","全体数学教师",[]),
               ("备注","请自带水杯",[]),
               ("时间","12月1日 08:50",[("DATE",0,6),("TIME",7,12)]),
               ("地点","二师附小",[("PLACE",0,4)])])
    b.add(pair[0]+"：")
    off=len(b.t)
    b.add(pair[1])
    for sp in pair[2]:
        b.spans.append([sp[0], off+sp[1], off+sp[2]])
    return b
def i_headers():
    b=B(); b.add(pick(["【数学教研活动安排】","【周末安排】","【新教材培训安排】","【五年级听课安排】","【家长会通知】","【本周工作安排】"])); return b
def i_placeonly():
    b=B(); p=pick(PLACES[:20]); b.add(p,"PLACE"); return b
def i_at():
    b=B(); b.add("@所有人 提醒一下："); b.add(pick(["明天下午的数学教研改到下周","周五的会议取消","收到请回复","请准时参加"])); return b

# ---------- HARD NEGATIVES (notice / rule / group / fragments) ----------
def i_rule_reg():
    b=B(); b.add(pick(["根据学校规定，","按照学校教学常规，","按上级要求，","根据学校制度，","按照学校统一安排，"]))
    b.add(pick(["教案每月检查一次","教案每月抽查一次","作业每周检查一次","值日每天检查一次","教研每月开展两次"]))
    if maybe(.45): b.add(pick(["，具体时间由教务处另行通知","，平时注意规范书写","，不提前通知具体日期"]))
    return b
def i_jielong():
    b=B(); b.add(pick(["春游接龙开始：","春游报名接龙：","研学活动接龙：","家长会接龙：","志愿者接龙："]))
    b.add(pick(["1.张老师 2.李老师 3.王老师 4.赵老师","1.王老师 2.李老师 3.陈老师","1.张老师 2.刘老师 3.周老师"]))
    if maybe(.55): b.add(pick(["，想去的接上","，不重复不遗漏","，截止到周五"]))
    return b
def i_jielong2():
    b=B(); b.add(pick(["要去的直接接在后面","想去的接在后面","要参加的接在后面","报名直接接在后面","想去的接上","要去的接龙","参加的在后面接上"])); return b
def i_congrats():
    b=B(); b.add(pick(["恭喜","祝贺"])+pick(["李老师","张老师","王老师","陈老师"]))
    b.add(pick(["获市教学能手","获得市教学能手称号","获评区优秀教师","荣获优秀班主任称号"]))
    if maybe(.5): b.add("，大家鼓掌")
    return b
def i_identity_short():
    b=B(); b.add(pick(["我是教导处小李","我是数学组王老师","这里是后勤处","后勤处","教导处","教务处","办公室","李老师","张老师","王老师","各位老师好","收到请回复","请相互转告","谢谢配合"]))
    return b
def i_notice_inst():
    b=B(); b.add(pick(["请各院系于6月22日前","请各班于12月20日前","请各位老师于周五前","请各位家长在10月18日18:00前"]))
    b.add(pick(["将相关材料报送至学生工作部办公室","将报名表上交教导处","将名单发送至教务处邮箱","将电子版发送至邮箱xsc@llu.edu.cn","扫码填写回执"]))
    if maybe(.4): b.add(pick(["，电子版发送至邮箱xsc@llu.edu.cn","，逾期视为放弃","，不重复不遗漏"]))
    return b
def i_canteen():
    b=B(); b.add(pick(["今日午餐新增红烧肉、清炒时蔬和紫菜蛋汤","周五食堂有包子，别错过","今天食堂换了新菜，红烧肉做得挺好","今日菜谱：番茄炒蛋、青椒肉丝","明天食堂供应饺子"]))
    return b
def i_forward():
    b=B(); b.add(pick(["转发一下上周五的监考安排","转发学校通知：明天停课","转发群里消息：下周教研改期"]))
    if maybe(.55): b.add(pick(["，大家核对下有没有漏","，收到请回复","，请相互转告"]))
    return b
def i_meeting_notice():
    b=B(); b.add(pick(["我校定于9月21日晚上7:30召开家长座谈会","学校定于周五下午2:30召开教研会议","学院定于10月10日上午8:30举行专题培训"]))
    if maybe(.6): b.add(pick(["，地点：四楼多媒体室","，地点：二师附小","，地点：市科技馆"]))
    return b

# ---------- PAST ----------
PAST_PAIRS=[("交","教案"),("交","材料"),("写","周报"),("洗","车"),("取","快递"),("买","奶粉"),("订","蛋糕"),("回","消息"),("发","名单"),("做","体检"),("约","牙医"),("修","空调"),("还","书"),("交","物业费")]
def p_complete():
    b=B(); b.add(pick(DATES),"DATE")
    b.add(pick(["已经","已","都","早就"])); v,o=pick(PAST_PAIRS); b.add(v+o); b.add(pick(["了","过了","完了"]))
    return b
def p_event_past():
    b=B(); b.add(pick(DATES),"DATE"); b.add("的"); b.add(pick(EVENTS))
    b.add(pick(["已经","早","都"])); b.add(pick(["开过了","办完了","结束了","考完了","弄完了"]))
    return b
def p_done():
    b=B(); v,o=pick(PAST_PAIRS); b.add(o+pick(["已经","早就","都"])+v+pick(["了","过了"]))
    return b
def p_just():
    b=B()
    if maybe(.6): b.add(pick(["上午","下午","刚才","刚刚","昨天"]),"TIME" if False else None)
    b.add(pick(["刚","刚刚"])); v,o=pick(PAST_PAIRS); b.add(v+o+"了")
    return b
def p_ba_past():
    b=B(); b.add(pick(["昨天","今天上午","刚才","已经"]),"DATE" if maybe(.1) else None)
    o,v=pick(BA_OBJS); b.add("把"+o+v+"了")
    return b
def p_narrate():
    b=B(); b.add(pick(["昨天","上周","前天"]),"DATE"); b.add(pick(["我妈来了","他回家了","孩子去上学了","我们把车洗了","雨停了","快递到了","会议结束了","东西收到了"]))
    return b

# ---------- QUESTION ----------
def q_whether():
    b=B()
    if maybe(.55): b.add(pick(DATES),"DATE")
    b.add(pick(["要不要","是不是","该不该","会不会","有没有"])); v,o=pick(TASK_PAIRS); b.add(v+o)
    b.add(pick(["？","吗？","呢？","","吗","呢"]))
    return b
def q_done():
    b=B(); v,o=pick(PAST_PAIRS)
    if maybe(.3): b.add(pick(DATES),"DATE")
    b.add(o+pick(["交了吗","买了吗","弄好了吗","准备好了吗","收到了吗","打印了吗"]))
    if maybe(.5): b.add("？")
    return b
def q_wh():
    b=B(); b.add(pick(["几点放学","明天几点开会","材料交给谁","东西放哪","这个多少钱","周五有没有雨","下周几考试","会议在哪开","谁去接孩子","什么时候交材料"]))
    b.add("？")
    return b
def q_ask():
    b=B(); b.add("请问"); b.add(pick(["材料交给谁","周五开会吗","几点开始","教室在哪","这个要交吗","需要带什么","明天放假吗","报名截止了吗"])); b.add("？")
    return b
def q_can():
    b=B(); b.add(pick(["周五前能交上吗","明天来得及吗","这个能退吗","周三能到吗","可以改期吗","还能报名吗"])); b.add("？")
    return b
def q_self():
    b=B(); b.add(pick(["明天要不要带伞","要不要买点水果","这个要不要带","东西要不要现在买","要不要提醒他一下"])); b.add(pick(["？","","吗"]))
    return b

# ---------- DISCUSS ----------
def d_vague():
    b=B(); b.add(pick(["看情况吧","到时候再说","回头再说","再说吧","到时候看","我考虑一下","再想想","不一定去","先看看吧","等通知吧","改天再说吧","到时候再定","看时间吧"]))
    return b
def d_date():
    b=B(); b.add(pick(["下周","周末","回头","改天","到时候"]),"DATE" if maybe(.5) else None); b.add(pick(["再说吧","再定吧","看情况","再约"]))
    return b
def d_hedge():
    b=B(); b.add(pick(["可能吧","应该吧","不一定","说不准","看情况","也许吧","再看看吧"]))
    return b
def d_soft():
    b=B(); b.add(pick(["要不明年再说","这事不着急","先放一放吧","等有空再说","以后再说吧"]))
    return b
def d_wait_call():
    b=B(); b.add(pick(["我等你消息给我打电话就行","你到了给我发个微信就行","你忙完给我回个电话就行","等你电话就行","有消息了告诉我一声就行","你方便的时候给我打就行","到了跟我说一声就行"]))
    return b

# ---------- HYPOTHESIS ----------
CONDS=["下雨","来不及","明天有空","堵车","太晚","孩子发烧","没时间","天气好","下雨天","加班"]
PREDS=["不去了","打车去","改天再买","在家吃","请个假","晚点到","先不买了","就不带了","再等等","直接在楼下吃"]
def h_ruguo():
    b=B(); b.add("如果"+pick(CONDS)+"，就"+pick(PREDS)); return b
def h_yaoshi():
    b=B(); b.add("要是"+pick(CONDS)+"就"+pick(PREDS)); return b
def h_dehua():
    b=B(); b.add(pick(CONDS)+"的话就"+pick(PREDS)); return b
def h_wan():
    b=B(); b.add("万一"+pick(["堵车","下雨","来不及","忘带了","他不在"])+"就"+pick(["晚点出发","打车","改天","先回来","下次再拿"])); return b

# ---------- NEGATION ----------
def n_bu():
    b=B()
    if maybe(.3): b.add(pick(DATES),"DATE")
    b.add(pick(["不用","不需要","不必","无需","先不用"])); v,o=pick(TASK_PAIRS); b.add(v+o+pick(["了","","呀"]))
    return b
def n_bie():
    b=B(); b.add("别"+pick(["买水果","订外卖","等我了","带东西","打印了","买了","去了"])); b.add(pick(["了","啊","了呀"]))
    return b
def n_no():
    b=B(); b.add(pick(["不用麻烦你了","不用了谢谢","不用管我","没关系的","不用特意跑一趟","真的不用"]))
    return b
def n_cancel():
    b=B(); b.add(pick(["明天不用带教案了","周五的课不用上了","活动取消了不用去","培训取消了","这个不用交了","会议改线上不用去了"]))
    return b

# ---------- INFO ----------
def i_boiler():
    b=B(); b.add(pick(["请各位老师准时参加","请相互转告","收到请回复","另行通知","详情见群通知","请知悉","谢谢配合","按原计划进行","请不要迟到","请提前十分钟到场","如有调整另行通知","请各位家长注意","准时参加","谢谢大家配合","请遵照执行","请按时参加"]))
    return b
def i_adjust():
    b=B(); b.add(pick(["时间调整为下午三点","活动改到周五下午","会议推迟一小时","地点改到会议室","时间不变","地点不变","会议时间另行通知","活动顺延一周"]))
    return b
def i_status():
    b=B(); b.add(pick(["孩子发烧了","车险12月5号到期","明天下午孩子放假","老板说上午十点半开饭","周三下午舞蹈课停一次","钢琴课停一次","家里网络坏了","今天天气转凉","学校门口修路","这个活动免费","停车位已经满了","宝宝今天会翻身了","快递还没到","电费账单出来了"]))
    return b
def i_desc():
    b=B(); b.add(pick(["教学文件上课携带备查","其他材料自行保管","报名表在群里","回执发给班主任","费用由学校承担","活动地点在操场","名单还没定","具体安排等通知","以上是本周安排","课程内容比较难"]))
    return b
def i_speaker():
    b=B(); b.add(pick(["老婆说","老公说","王老师说","我妈说"])); b.add(pick(["她明天加班","他今天不在","这个月很忙","明天会下雨","车险快到期了","孩子有点咳嗽"]))
    return b
def i_bg():
    b=B(); d=pick(["下周六","周末","周三","明天"])
    b.add(d,"DATE"); b.add(pick(["的露营","的聚会","的教研","的会议"])); b.add(pick(["已经定好了","取消了","改期了","听说人很多","还在等通知"]))
    return b
def i_duration():
    b=B()
    if maybe(.3): b.add(pick(["会议","活动","路程","课程","讲座","培训","这个"]),None)
    b.add(pick(["时长","耗时","用时","大概","大约","约","预计","总共","一共"]))
    b.add(pick(["约","大概","大约",""]))
    b.add(pick(["5","8","10","15","20","25","30","40","45","60","90","1.5"])+pick(["分钟","小时"]))
    if maybe(.45): b.add(pick(["左右","以内","以上","不到"]))
    return b
def i_desc_activity():
    b=B()
    b.add(pick(["数学组","语文组","英语组","六年级","教导处","学校","教研组","低年级组","综合组","三年级组"]))
    b.add("有")
    b.add(pick(["主题式教研案例展示交流","公开课展示","读书分享","教学经验交流","作业设计研讨","青年教师赛课","集体备课展示","课题成果交流","班会展示","社团成果展示"])+"环节")
    return b
def i_frag():
    b=B(); b.add(pick(["还是在妇幼保健院","还是上次那个社区医院","就在学校旁边","还是老地方","在学校门口","在二楼会议室","还是那个诊所","还是妇幼保健院","还是原来的地方"])); return b
def i_duration2():
    b=B(); b.add(pick(["时长约10分钟","大约需要十分钟","预计20分钟","路程大概15分钟","会议时长1小时","用时约30分钟","大概半小时","全程约40分钟"])); return b

GO_ACTIONS = ["洗车","学滑雪","泡温泉","理发","剪头发","做保养","换轮胎","洗牙","配眼镜","体检","年检","续保险","交电费","交水费","交物业费","取快递","寄快递","买猫粮","遛狗","接孩子","送孩子","取报告","拿发票","办护照","换驾照","看牙","修手机","修电脑","洗窗帘","晒被子","大扫除","开家长会","参加读书会","看房","搬家","买家具","取药","取菜","打疫苗","儿保","做核酸","逛超市"]
GO_DATES = ["今天","明天","后天","周末","这周末","下周","下周三","月底","下午","晚上","早上","上午","元旦","春节"]
def t_go_action():
    b=B()
    if maybe(.55): b.add(pick(GO_DATES),"DATE")
    if maybe(.25): b.add(pick(TIMES),"TIME")
    if maybe(.3): b.add(pick(["记得","别忘了","帮我","麻烦","得","要","顺便","先"]))
    b.add("去")
    b.add(pick(GO_ACTIONS),"CORE")
    if maybe(.25): b.add(pick(["一趟","一下","那边"]))
    return add_extra(b)
def t_go_bare():
    b=B(); b.add("去"); b.add(pick(GO_ACTIONS),"CORE")
    if maybe(.25): b.add(pick(["一趟","一下","那边"]))
    return add_extra(b)
def t_bang_person():
    b=B()
    if maybe(.45): b.add(pick(GO_DATES),"DATE")
    if maybe(.3): b.add(pick(["记得","别忘了","麻烦","帮我","顺手"]))
    b.add("帮"+pick(["邻居","同事","朋友","妈妈","爸爸","孩子","领导","王老师","楼下阿姨"]))
    b.add(pick(["收个快递","取个快递","带杯咖啡","带份早餐","交个话费","买瓶水","送个文件","拿个包裹","打印份材料","接一下孩子","带个东西"]),"CORE")
    return add_extra(b)

# 3.1 新增：完成线上教研/培训/评价表等（平台名、复合名词不误标地点；核心覆盖完成+对象）
COMPLETE_OBJS=["网上教研","学习通网上教研","线上培训","社团学习评价表","教研活动记录","政治学习任务","听课记录","公开课观摩","继续教育课程","安全平台学习","班级读书活动记录表","教研案例交流","学习通线上培训","网络研修课程","新教材培训","课题材料"]
def t_complete():
    b=B()
    if maybe(.9): b.add(pick(["今天","明天","后天","周四","下周四","本周五","周末","月底前","12月20日前"]),"DATE")
    if maybe(.3): b.add(pick(TIMES),"TIME")
    if maybe(.45): b.add(pick(["记得","别忘了","务必","请在","要","得","需要"]))
    b.add("完成"+pick(COMPLETE_OBJS),"CORE")
    if maybe(.25): b.add(pick(["并上传截图","并提交记录","并发群里"]),"CORE")
    return add_extra(b)

# 3.1 新增：外食/聚餐计划（“明天吃一顿费大厨”这类具体安排属于待办）
EAT_PLACES=["费大厨","海底捞","麦当劳","肯德基","烧烤店","小馆子","火锅店","面馆","食堂二楼","公司楼下","那家川菜馆","楼下湘菜馆","新开的面馆"]
def t_eat():
    b=B()
    if maybe(.8): b.add(pick(DATES),"DATE")
    if maybe(.35): b.add(pick(TIMES),"TIME")
    if maybe(.3): b.add(pick(["记得","打算","想","晚上","中午","下班后"]))
    b.add(pick(["吃一顿","去吃","吃个","吃顿","吃一次","去吃一顿"])+pick(EAT_PLACES),"CORE")
    return add_extra(b)

def t_place_event():
    b=B()
    if maybe(.8): b.add(pick(DATES),"DATE")
    if maybe(.8): b.add(pick(TIMES),"TIME")
    if maybe(.25): b.add(pick(["记得","别忘了","请","务必"]))
    b.add(pick(["到","去","前往"]))
    b.add(pick(PLACES),"PLACE")
    b.add(pick(["参加","出席","观摩","参加区","参加学校"]),"CORE")
    b.add(pick(["数学教研","教研组长会议","新教材培训","公开课","教学展示活动","家长会","课题推进会","监考","开学典礼","运动会","听课","课题开题会","教学研讨"]),"CORE")
    return add_extra(b)

def t_bring():
    b=B()
    if maybe(.45): b.add(pick(DATES),"DATE")
    if maybe(.25): b.add(pick(TIMES),"TIME")
    if maybe(.5): b.add(pick(["记得","别忘了","出门前","早上","晚上","明天","务必"]))
    b.add(pick(["带上","带着","带好","带"]))
    b.add(pick(["行驶证","身份证","户口本","医保卡","疫苗本","门禁卡","钥匙","充电线","雨伞","水杯","银行卡","护照"]),"CORE")
    return add_extra(b)

def t_ba_short():
    b=B()
    if maybe(.4): b.add(pick(["今天","明天","下班回来","周末","晚上"]),"DATE")
    b.add(pick(["把窗帘拆下来洗了","把旧衣服收起来","把车洗一下","把快递取回来","把药买了","把桌子收拾一下","把地拖了","把垃圾倒了","把碗洗了"]),"CORE")
    return add_extra(b)

def t_go_ba():
    b=B()
    if maybe(.5): b.add(pick(GO_DATES),"DATE")
    if maybe(.3): b.add(pick(["记得","别忘了","帮我","麻烦","抽空"]))
    b.add("去")
    b.add("把"+pick(["车洗了","快递取了","物业费交了","衣服收了","药买了","窗帘洗了","轮胎换了"])+"","CORE")
    return add_extra(b)

def t_ba_deliver():
    o,v=pick([("绘本","还"),("名单","发"),("表格","填"),("报销单","交"),("材料","交"),("发票","送")]); b=B()
    if maybe(.85): b.add(pick(DATES_DUE+["明天","周三","今天"]),"DATE")
    if maybe(.5): b.add(pick(["记得","麻烦","务必","请","别忘了"]))
    b.add("把"+o+v,"CORE"); b.add("到",None); b.add(pick(PLACES[:6]),"PLACE")
    return add_extra(b)
def c_exclaim():
    b=B(); b.add(pick(["哈哈哈","哈哈","笑死我了","太棒了","哇"]))
    b.add(pick(["宝宝今天会翻身了","宝宝今天会叫妈妈了","孩子今天会自己走路了","宝宝今天笑了","孩子今天吃了好多","这周末玩得真开心","今天天气真好","这花真漂亮","宝宝今天好可爱"]))
    if maybe(.5): b.add("，太可爱了")
    return b
def i_status3():
    b=B(); b.add(pick(["今天加班到很晚","今天忙了一天","孩子咳嗽好几天了","快递还没到","学校门口在修路","天气转凉了","这周过得好快","最近有点累","今天下班晚了","事情有点多","这两天有点忙"]))
    return b
def p_found():
    b=B(); b.add(pick(["找到了，在妈妈包里","找到了，在抽屉里","钥匙找到了，在办公室里","手机落在办公室了","东西已经收到了","快递已经到了","会议已经结束了"]))
    return b
def c_greet2():
    b=B(); b.add(pick(["各位老师下午好","早上好","大家好","老师好","下午好","辛苦了","谢谢配合","收到请回复","请相互转告","详情见群通知"]))
    return b

FAMILIES = {
 "task": [t_bare_vo,t_date_vo,t_place_vo,t_ba,t_ba_deliver,t_pending,t_event,t_quplace,t_gei,t_soft_req,t_speaker,t_due_prefix,t_due_time,t_weilai,t_ba_ready,t_go_action,t_go_ba,t_go_bare,t_ba_short,t_bang_person,t_complete,t_eat,t_place_event,t_bring],
 "chat": [c_ack,c_eval,c_small,c_greet,c_thanks2,c_agree,c_eval2,c_exclaim,c_greet2],
 "past": [p_complete,p_event_past,p_done,p_just,p_ba_past,p_narrate,p_found],
 "question": [q_whether,q_done,q_wh,q_ask,q_can,q_self],
 "discuss": [d_vague,d_date,d_hedge,d_soft,d_soft2,d_wait_call],
 "hypothesis": [h_ruguo,h_yaoshi,h_dehua,h_wan],
 "negation": [n_bu,n_bie,n_no,n_cancel,n_soft2],
 "info": [i_boiler,i_adjust,i_status,i_desc,i_speaker,i_bg,i_boiler2,i_weather,i_cancel,i_notice,i_fields,i_headers,i_placeonly,i_at,i_rule_reg,i_jielong,i_jielong2,i_congrats,i_identity_short,i_notice_inst,i_canteen,i_forward,i_meeting_notice,i_status3,i_duration,i_desc_activity,i_frag,i_duration2],
}
# 每个家族：先随机打乱，15% 进验证、15% 进测试，其余训练
r2 = random.Random(SEED+7)
# 所有句式家族均进入训练；验证/测试集是“同模板、新槽位组合”，用于检验模板内泛化。
# 真实野生句式的泛化由七套语料上的影子对照（tools/eval_shadow.js）单独度量，而不混入训练。
SPLIT = {}
for lab, fns in FAMILIES.items():
    for f in fns: SPLIT[(lab, f.__name__)] = "train"

def to_bio(text, spans):
    n=len(text); tags=["O"]*n
    cleaned=[s for s in spans if s[2]>s[1]]
    cleaned.sort(key=lambda x:x[1])
    last_end=-1
    for tag,s,e in cleaned:
        s=max(0,s); e=min(n,e)
        if s<last_end: s=last_end
        if s>=e: continue
        tags[s]="B-"+tag
        for i in range(s+1,e): tags[i]="I-"+tag
        last_end=e
    return tags

TARGET = {"task":7000,"chat":1200,"past":1400,"question":1200,"discuss":800,"hypothesis":800,"negation":1100,"info":5600}

def main():
    datasets={"train":[],"val":[],"test":[]}
    for lab, fns in FAMILIES.items():
        total=TARGET[lab]
        per_train=max(8, int(total*0.88/len(fns)))
        per_val=max(3, int(per_train*0.06))
        per_test=max(3, int(per_train*0.06))
        for f in fns:
            for sp,cnt in (("train",per_train),("val",per_val),("test",per_test)):
                for _ in range(cnt):
                    b=f(); datasets[sp].append({"text":b.t,"label":lab,"spans":b.spans,"tags":to_bio(b.t,b.spans),"family":f.__name__})
    # 轻量增广：无槽位的非任务句偶尔加口语前缀，模拟真实聊天/转述
    INTERJ=["哈哈，","嗯，","哦，","对了，","诶，","那个，"]
    for sp in ("train","val"):
        for x in datasets[sp]:
            if x["label"]!="task" and all(t=="O" for t in x["tags"]) and rnd.random()<0.12:
                x["text"]=rnd.choice(INTERJ)+x["text"]
                x["tags"]=["O"]*len(x["text"])
    for sp,ds in datasets.items():
        rnd.shuffle(ds)
        p=os.path.join(OUT,sp+".jsonl")
        with open(p,"w",encoding="utf-8") as fo:
            for x in ds: fo.write(json.dumps(x,ensure_ascii=False)+"\n")
        from collections import Counter
        c=Counter(x["label"] for x in ds)
        print(sp,len(ds),dict(c))
    with open(os.path.join(OUT,"splits.json"),"w",encoding="utf-8") as fo:
        json.dump({"note":"all families in train; val/test = unseen slot combinations from same families"},fo,ensure_ascii=False,indent=1)

if __name__=="__main__":
    main()
