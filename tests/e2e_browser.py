# -*- coding: utf-8 -*-
"""日格 Argus 3.6.3 浏览器端到端检查（Playwright + 无头 Chromium）。
运行：python3 tests/e2e_browser.py
说明：脚本自带本地静态服务器，不依赖外部网络；仅验证界面主流程，不写入用户数据。
"""
import json, os, threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8791

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

def serve():
    handler = functools.partial(QuietHandler, directory=ROOT)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

results = []
def check(cond, name, extra=""):
    results.append((bool(cond), name, extra))
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if (extra and not cond) else ""))

def main():
    srv = serve()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
        pg.goto("http://127.0.0.1:%d/index.html" % PORT)
        pg.wait_for_function("window.ArgusModel && ArgusModel.isReady()", timeout=5000)
        pg.wait_for_timeout(400)

        check("日格" in pg.title(), "页面加载成功")
        chunks = pg.evaluate("segment('提醒各位班主任周五前交班级榜样学生材料')")
        check(chunks == ["提醒", "各位", "班主任", "周五", "前", "交", "班级", "榜样", "学生", "材料"], "大爆炸词块：全字保留、榜样/材料不被拆", chunks)
        chunks2 = pg.evaluate("segment('明天下午三点在教室开家长会')")
        check(chunks2 == ["明天", "下午", "三点", "在", "教室", "开", "家长会"], "大爆炸词块：mini 就绪时日期时间拆块但不丢字", chunks2)
        check(pg.evaluate("segment('12月29号下午2点在二楼会议室组织大扫除').join('') === '12月29号下午2点在二楼会议室组织大扫除'"), "大爆炸词块：拼回与原文逐字一致")
        check(pg.locator('[data-act="openPaste"]').count() >= 1, "主页出现粘贴入口")
        check(pg.locator(".home").count() == 1 and pg.locator(".hm-num").count() == 1 and pg.locator(".hm-wk").count() == 1,
              "主页采用 V3.6「晨光日历」报头结构")
        check(pg.locator(".hm-tempty").count() == 1 and "今天空着" in pg.locator(".home").inner_text(), "无任务时今天显示空态")
        check(pg.locator(".hm-rday").count() == 7 and pg.locator(".hm-rday .hm-rt i").count() == 0, "无任务时周尺 7 天且无刻度")
        check(pg.locator(".hm-later").count() == 0, "没有以后任务时不显示以后行")

        # 版本号
        pg.locator('[data-act="openQuickMenu"]').first.click()
        pg.wait_for_timeout(150)
        pg.locator('[data-act="openSettings"]').first.click()
        pg.wait_for_timeout(200)
        body = pg.locator("#app").inner_text()
        check("V4.1.2" in body and "Argus 4.1.0" in body and "mini 1770K" in body, "设置页分开展示应用版本 V4.1.2、模型号 Argus 4.1.0 与 mini 1770K", body[:220])
        pg.locator('[data-act="backHome"]').first.click()
        pg.wait_for_timeout(150)

        def open_parse(text):
            pg.locator('[data-act="openPaste"]').first.click()
            pg.wait_for_timeout(150)
            pg.fill("#pasteInput", text)
            pg.locator('[data-act="doParse"]').click()
            pg.wait_for_timeout(250)

        # 1) 双任务口语：两张高置信默认勾选
        open_parse("老婆说明天下午顺便把快递取了，别忘了给娃买奶粉")
        cards = pg.locator("#draftCards .pcard .ptitle").all_text_contents()
        check(cards == ["取快递", "给娃买奶粉"], "口语双任务渲染为两张卡", cards)
        check(pg.locator("#draftCards .pcard.sel").count() == 2, "高置信任务默认勾选")
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(150)

        # 1.5) 3.1 标题修复：完成学习通网上教研 → 完成网上教研
        open_parse("周末完成学习通网上教研")
        fix_cards = pg.locator("#draftCards .pcard .ptitle").all_text_contents()
        check(fix_cards == ["完成网上教研"], "守卫标题：周末完成学习通网上教研→完成网上教研", fix_cards)
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)

        # 2) 待确认不默认勾选并显示依据
        open_parse("明天下午社团活动，奶粉快没了")
        cards2 = pg.locator("#draftCards .pcard .ptitle").all_text_contents()
        check("社团活动" in cards2, "时间锚点事件成卡", cards2)
        sel2 = pg.locator("#draftCards .pcard.sel .ptitle").all_text_contents()
        check("奶粉快没了" not in sel2, "低置信候选不默认勾选", sel2)
        why = pg.locator("#draftCards .pwhy").all_text_contents()
        check(any("依据" in w for w in why), "候选卡展示依据", why)
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)

        # 2.5) mini 补位：默认开启，守卫漏掉的短句生成待确认卡；可关闭
        open_parse("去洗车")
        as_cards = pg.locator("#draftCards .pcard .ptitle").all_text_contents()
        check(as_cards == ["洗车"], "mini 补位为守卫漏掉的短句生成候选", as_cards)
        check(pg.locator("#draftCards .pcard.sel").count() == 0, "mini 补位候选不默认勾选")
        as_why = pg.locator("#draftCards .pwhy").all_text_contents()
        check(any("mini 补位" in w for w in as_why), "mini 补位候选标注依据", as_why)
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)
        pg.locator('[data-act="openQuickMenu"]').first.click()
        pg.wait_for_timeout(120)
        pg.locator('[data-act="openSettings"]').first.click()
        pg.wait_for_timeout(180)
        st_body = pg.locator("#app").inner_text()
        check("mini 补位：已开启" in st_body, "设置页显示 mini 补位默认开启", st_body[-200:])
        pg.locator('[data-act="toggleAssist"]').first.click()
        pg.wait_for_timeout(150)
        check("mini 补位：已关闭" in pg.locator("#app").inner_text(), "设置页可关闭 mini 补位")
        pg.locator('[data-act="backHome"]').first.click()
        pg.wait_for_timeout(150)
        open_parse("小蓝本放书包里，明天下午社团活动")
        lo_after_off = pg.locator(".unknown-box .cand").all_text_contents()
        check(pg.locator("#draftCards .pcard").count() >= 1 and any("小蓝本" in x for x in lo_after_off),
              "关闭 mini 补位后守卫漏掉的片段仍进未识别区",
              (pg.locator("#draftCards .pcard .ptitle").all_text_contents(), lo_after_off))
        pg.wait_for_timeout(100)

        # 3) 未识别片段 → 手动建卡 → 学习 → 下次自动识别（保持 mini 补位关闭，保证片段留在未识别区）
        pg.locator('[data-act="reparse"]').click()
        pg.wait_for_timeout(100)
        pg.fill("#pasteInput", "小蓝本放书包里，明天下午社团活动")
        pg.locator('[data-act="doParse"]').click()
        pg.wait_for_timeout(250)
        check(pg.locator(".unknown-box .cand").count() >= 1, "未识别片段在结果页可见")
        lo_txt = pg.locator(".unknown-box .cand").first.inner_text()
        check("小蓝本" in lo_txt, "未识别片段内容正确", lo_txt)
        pg.locator(".unknown-box .cand").first.click()
        pg.wait_for_timeout(200)
        check(pg.locator('[data-act="mUseRec"]').count() >= 1, "点片段进入手动建卡并给出推荐标题")
        pg.locator('[data-act="mUseRec"]').click()
        pg.wait_for_timeout(100)
        pg.locator('[data-act="mSave"]').click()
        pg.wait_for_timeout(350)
        check("已记住" in pg.locator("#toast").inner_text(), "保存后提示已记住")
        check(pg.locator(".unknown-box .cand").count() == 0, "建卡后该片段从待处理列表移除")
        pl = pg.evaluate("localStorage.getItem('rige_personal_v1')")
        pdata = json.loads(pl) if pl else {}
        check(len(pdata.get("exemplars", [])) >= 1 and len(pdata.get("lexicon", [])) >= 1, "学习记录写入本机 localStorage", pdata)
        # 关闭 sheet，重新粘贴同一句
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)
        open_parse("小蓝本放书包里")
        check(pg.locator("#draftCards .pcard").count() == 1, "学习后同句直接出卡（不再走手动）")
        t_learned = pg.locator("#draftCards .pcard .ptitle").first.inner_text()
        check("小蓝本" in t_learned, "学习后的标题来自上次手动选择", t_learned)
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)

        # 4) 改标题学习 + 撤销
        open_parse("周五充电，周末要用车")
        check(pg.locator("#draftCards .pcard").count() == 1, "同日背景句不误拆")
        pg.locator('[data-act="editDraft"]').first.click()
        pg.wait_for_timeout(150)
        pg.fill("#e_title", "给车充电")
        pg.locator('[data-act="saveEditor"]').click()
        pg.wait_for_timeout(250)
        check("已记住标题改法" in pg.locator("#toast").inner_text(), "改标题后提示已记住")
        pl2 = json.loads(pg.evaluate("localStorage.getItem('rige_personal_v1')"))
        check(any(x.get("text") == "车充电" or x.get("text") == "给车充电" for x in pl2.get("lexicon", [])), "改标题写入个人词典", pl2.get("lexicon"))
        before_n = len(pl2.get("lexicon", [])) + len(pl2.get("exemplars", []))
        pg.locator('[data-act="undoLearn"]').click()
        pg.wait_for_timeout(150)
        pl3 = json.loads(pg.evaluate("localStorage.getItem('rige_personal_v1')"))
        after_n = len(pl3.get("lexicon", [])) + len(pl3.get("exemplars", []))
        check(after_n < before_n, "撤销学习恢复学习前状态", (before_n, after_n))
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)

        # 5) 设置页学习记录面板与备份载荷
        pg.locator('[data-act="openQuickMenu"]').first.click()
        pg.wait_for_timeout(120)
        pg.locator('[data-act="openSettings"]').first.click()
        pg.wait_for_timeout(180)
        check("已学会" in pg.locator("#app").inner_text(), "设置页显示学习摘要")
        pg.locator('[data-act="openLearn"]').first.click()
        pg.wait_for_timeout(200)
        learn_text = pg.locator("#sheet-root").inner_text()
        check("我的学习记录" in learn_text and ("学会的词" in learn_text or "记住的说法" in learn_text), "学习记录面板可查看", learn_text[:120])
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)
        payload = pg.evaluate("JSON.stringify(backupPayload())")
        bj = json.loads(payload)
        check("personal" in bj and "tasks" in bj, "备份载荷包含学习数据")

        # 5.5) mini 补位与影子：已加载、有观察、可复制摘要、可导出、可清空
        st_text = pg.locator("#app").inner_text()
        check("已加载 mini 1770K" in st_text and "mini 补位" in st_text, "设置页显示 mini 已加载与补位状态", st_text[-200:])
        check("mini 补位：已关闭" in st_text, "步骤3关闭的 mini 补位状态保持")
        pg.locator('[data-act="toggleAssist"]').first.click()
        pg.wait_for_timeout(150)
        check("mini 补位：已开启" in pg.locator("#app").inner_text(), "设置页可重新开启 mini 补位")
        sh_stats = pg.evaluate("argusShadowStats()")
        check(sh_stats["clauses"] > 0, "解析后影子模式已观察分句", sh_stats)
        sh_raw = pg.evaluate("localStorage.getItem('rige_model_shadow_v1')")
        check(bool(sh_raw), "影子记录写入本机 localStorage")
        check(pg.locator('[data-act="toggleAssist"] .switch').count() == 1, "mini 补位已改为开关行")
        check(pg.locator('[data-act="openShadow"]').count() == 1 and "诊断与导出" in pg.locator("#app").inner_text(), "设置页用诊断与导出入口收纳调试功能")
        pg.locator('[data-act="openWeekDate"]').first.click()
        pg.wait_for_timeout(180)
        check(pg.locator("#sheet-root #s_week").count() == 1 and "2026年8月31日" in pg.locator("#app").inner_text(), "教学周日期行显示中文日期并可点开选择")
        pg.locator('#sheet-root [data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)
        pg.locator('[data-act="pasteBackup"]').first.click()
        pg.wait_for_timeout(180)
        check(pg.locator("#sheet-root #importText").count() == 1, "粘贴备份码导入收进独立面板")
        pg.locator('#sheet-root [data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)
        pg.locator('[data-act="openShadow"]').first.click()
        pg.wait_for_timeout(200)
        sh_sheet = pg.locator("#sheet-root").inner_text()
        check("mini · 记录与分歧" in sh_sheet and ("守卫：" in sh_sheet or "还没有分歧记录" in sh_sheet), "分歧记录面板可查看", sh_sheet[:160])
        check("训练反馈：已收集" in sh_sheet, "分歧面板显示训练反馈计数", sh_sheet[-300:])
        fb_raw = pg.evaluate("localStorage.getItem('rige_feedback_v1')")
        fbd = json.loads(fb_raw) if fb_raw else {}
        fb_items = fbd.get("items", [])
        check(len(fb_items) >= 1 and any(x.get("label") == "task" for x in fb_items),
              "手动建卡/改标题写入本地训练反馈", fb_items[:3])
        check(pg.locator('#sheet-root [data-act="exportFeedback"]').count() == 1, "分歧面板提供导出训练反馈按钮")
        with pg.expect_download() as fd_info:
            pg.locator('#sheet-root [data-act="exportFeedback"]').click()
        fd = fd_info.value
        check(fd.suggested_filename.startswith("日格训练反馈-") and fd.suggested_filename.endswith(".jsonl"),
              "训练反馈可导出为 JSONL 文件", fd.suggested_filename)
        fb_lines = []
        with open(fd.path(), encoding="utf-8") as _f:
            for _line in _f:
                if _line.strip():
                    try:
                        fb_lines.append(json.loads(_line))
                    except Exception:
                        pass
        fb_kind_label = [x for x in fb_lines if x.get("kind") == "label"]
        fb_kind_shadow = [x for x in fb_lines if x.get("kind") == "shadow"]
        check(len(fb_kind_label) >= 1 and len(fb_kind_shadow) >= 1 and
              all(x.get("label") in ("task", "not_task") for x in fb_kind_label),
              "导出 JSONL 同时包含 label 与 shadow 行", (len(fb_kind_label), len(fb_kind_shadow)))
        check(pg.locator('#sheet-root [data-act="copyShadow"]').count() == 1, "分歧面板提供复制摘要按钮")
        pg.locator('#sheet-root [data-act="copyShadow"]').click()
        pg.wait_for_timeout(300)
        copy_toast = pg.locator("#toast").inner_text()
        check(("摘要已复制" in copy_toast) or ("复制失败" in copy_toast), "复制摘要给出明确反馈", copy_toast)
        with pg.expect_download() as dl_info:
            pg.locator('#sheet-root [data-act="exportShadow"]').click()
        dl = dl_info.value
        check(dl.suggested_filename.startswith("日格模型影子记录-") and dl.suggested_filename.endswith(".json"), "影子记录可导出为JSON文件", dl.suggested_filename)
        pg.once("dialog", lambda d: d.accept())
        pg.locator('#sheet-root [data-act="clearShadow"]').click()
        pg.wait_for_timeout(250)
        sh_after = pg.evaluate("argusShadowStats()")
        check(sh_after["clauses"] == 0, "清空影子记录生效", sh_after)
        pg.locator('.sclose[data-act="closeSheet"]').first.click()
        pg.wait_for_timeout(120)

        # 5.8) 待办清单：入口在输入左侧、回车添加、空心圆点、点击变灰划掉、删除、备份携带、早 8 点清理
        pg.locator('[data-act="backHome"]').first.click()
        pg.wait_for_timeout(180)
        bottom_acts = pg.evaluate("Array.from(document.querySelectorAll('.bottom [data-act]')).map(function(x){return x.getAttribute('data-act');})")
        check(bottom_acts == ["openTodos", "openPaste"], "主页底部：待办按钮在输入左侧", bottom_acts)
        pg.locator('[data-act="openTodos"]').first.click()
        pg.wait_for_timeout(200)
        check(pg.locator("#todoInput").count() == 1, "点击待办进入待办页面")
        check(pg.locator("#todoInput").evaluate("el => document.activeElement === el"), "待办页自动聚焦输入框")
        pg.fill("#todoInput", "买牛奶")
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(150)
        pg.fill("#todoInput", "给娃买奶粉")
        pg.locator('[data-act="addTodo"]').click()
        pg.wait_for_timeout(150)
        todo_texts = pg.locator("#todoList .todo-text").all_text_contents()
        check(todo_texts == ["买牛奶", "给娃买奶粉"], "待办：回车与添加按钮都能新增", todo_texts)
        check(pg.locator("#todoList .todo-item").count() == 2 and pg.locator("#todoList .todo-circle").count() == 2, "每条待办前有空心圆点")
        circle_css = pg.locator("#todoList .todo-circle").first.evaluate("el => { var c = getComputedStyle(el); return {r: c.borderRadius, bw: c.borderTopWidth, bg: c.backgroundColor}; }")
        check(circle_css["r"] == "50%" and circle_css["bw"] != "0px" and circle_css["bg"] in ("rgba(0, 0, 0, 0)", "transparent"),
              "圆点为空心（圆边框、无填充）", circle_css)
        # 点击第一条：变灰并划掉
        pg.locator("#todoList .todo-item").first.click()
        pg.wait_for_timeout(150)
        first_cls = pg.locator("#todoList .todo-item").first.get_attribute("class")
        deco = pg.locator("#todoList .todo-text").first.evaluate("el => { var c = getComputedStyle(el); return {line: c.textDecorationLine, color: c.color}; }")
        check("done" in first_cls and "line-through" in deco["line"], "点击待办后变灰并加删除线", (first_cls, deco))
        check_css = pg.locator("#todoList .todo-item.done .todo-circle").first.evaluate("el => getComputedStyle(el, '::after').borderRightWidth")
        check(check_css != "0px" and check_css != "", "已完成项圆点出现对勾", check_css)
        undone_css = pg.locator("#todoList .todo-item").nth(1).locator(".todo-text").evaluate("el => getComputedStyle(el).textDecorationLine")
        check(undone_css == "none", "未点击的待办不受影响", undone_css)
        # 备份载荷包含待办
        bj2 = json.loads(pg.evaluate("JSON.stringify(backupPayload())"))
        check([x.get("text") for x in bj2.get("todos", [])] == ["买牛奶", "给娃买奶粉"] and bj2["todos"][0].get("done") is True,
              "备份载荷包含待办与完成状态", bj2.get("todos"))
        # 左滑第二条露出删除，再点删除
        sw2 = pg.locator("#todoList .todo-swipe").nth(1)
        sbox = sw2.bounding_box()
        pg.mouse.move(sbox["x"] + sbox["width"] * 0.7, sbox["y"] + sbox["height"] / 2)
        pg.mouse.down()
        pg.mouse.move(sbox["x"] + sbox["width"] * 0.7 - 88, sbox["y"] + sbox["height"] / 2, steps=8)
        pg.mouse.up()
        pg.wait_for_timeout(360)
        check("open" in (sw2.get_attribute("class") or ""), "待办左滑露出删除按钮", sw2.get_attribute("class"))
        sw2.locator('[data-act="delTodo"]').click()
        pg.wait_for_timeout(180)
        check(pg.locator("#todoList .todo-text").all_text_contents() == ["买牛奶"], "左滑删除待办生效", pg.locator("#todoList .todo-text").all_text_contents())
        # 早 8 点自动清理：把 doneAt 改到昨天上午 9 点（其后的 8 点已过），重新加载后应被清掉
        pg.evaluate("""() => {
            var d = JSON.parse(localStorage.getItem('rige_todos_v1'));
            var y = new Date(); y.setDate(y.getDate() - 2); y.setHours(9, 0, 0, 0);
            d.items.forEach(function(x){ if(x.done){ x.doneAt = y.getTime(); } });
            localStorage.setItem('rige_todos_v1', JSON.stringify(d));
        }""")
        pg.reload()
        pg.wait_for_function("window.ArgusModel && ArgusModel.isReady()", timeout=5000)
        pg.wait_for_timeout(300)
        pg.locator('[data-act="openTodos"]').first.click()
        pg.wait_for_timeout(200)
        after_prune = pg.locator("#todoList .todo-text").all_text_contents()
        check(after_prune == [], "过期的已划掉待办在下次早上 8 点后被自动清除", after_prune)
        check(pg.locator("#todoList .todo-empty").count() == 1 and "暂无待办" in pg.locator("#app").inner_text(), "清空后显示带图标的空态与暂无待办", pg.locator("#app").inner_text()[-120:])
        # 清理时间点语义：7:59 完成 → 当天 8:00 清；8:01 完成 → 次日 8:00 清
        nt = pg.evaluate("""() => {
            var a = new Date(); a.setHours(7, 59, 0, 0);
            var b = new Date(); b.setHours(8, 1, 0, 0);
            var ca = todoNextClearTs(a.getTime()), cb = todoNextClearTs(b.getTime());
            return {a: new Date(ca).getHours(), b: new Date(cb).getHours(), bDay: new Date(cb).getDate() !== b.getDate()};
        }""")
        check(nt["a"] == 8 and nt["b"] == 8 and nt["bDay"], "清理时间语义：完成后的下一个早 8:00", nt)
        pg.locator('[data-act="backHome"]').first.click()
        pg.wait_for_timeout(150)


        # 7) V3.6 主页「晨光日历」：固定日期与样例任务下的结构、计数、交互、主题与窄屏
        home_ctx = b.new_context(viewport={"width": 390, "height": 844})
        hp = home_ctx.new_page()
        hp_errs = []
        hp.on("pageerror", lambda e: hp_errs.append(str(e)))
        hp.add_init_script("""
          (function(){
            try{
              var RealDate = Date;
              var fixed = new RealDate(2026, 11, 21, 10, 0, 0).getTime();
              class MockDate extends RealDate {
                constructor(...a){ if(a.length === 0) super(fixed); else super(...a); }
                static now(){ return fixed; }
              }
              window.Date = MockDate;
              function mk(id, title, date, time, anchor, priority){
                return {id:id, title:title, raw:"", note:"", date:date, time:time || null, anchor:anchor,
                  place:"", category:"个人", priority:priority, status:"todo", reference:false,
                  createdAt:1, updatedAt:1000 + priority};
              }
              var tasks = [
                mk("t1","完成网上教研","2026-12-21",null,"due",0),
                mk("t2","做鞋柜","2026-12-21",null,"occur",1),
                mk("t3","带咖啡薄荷糖","2026-12-21","15:00","due",1),
                mk("t4","买热饮料","2026-12-21",null,"due",1),
                mk("t5","批改单元测试卷","2026-12-22","19:00","due",0),
                mk("t6","准备家长会材料","2026-12-22",null,"due",1),
                mk("t7","打印复习资料","2026-12-22",null,"due",1),
                mk("t7b","整理作业本","2026-12-22",null,"due",1),
                mk("t8","社团学习评价表","2026-12-24",null,"due",1),
                mk("t9","交教学计划","2026-12-25","16:00","due",1),
                mk("t10","信用卡还款","2027-01-01",null,"due",1)
              ];
              localStorage.setItem("rige_tasks", JSON.stringify(tasks));
              localStorage.setItem("rige_todos_v1", JSON.stringify({v:1, items:[
                {id:"td1", text:"买牛奶", done:false, doneAt:null, createdAt:1},
                {id:"td2", text:"整理书桌", done:false, doneAt:null, createdAt:2},
                {id:"td3", text:"交水电费", done:false, doneAt:null, createdAt:3}
              ]}));
              localStorage.setItem("rige_settings", JSON.stringify({weekOneMonday:"2026-08-31", oddEvenStart:"odd", semesterName:"2026 秋季学期", theme:"blue"}));
              localStorage.setItem("rige_priority_model", "2");
            }catch(e){}
          })();
        """)
        hp.goto("http://127.0.0.1:%d/index.html" % PORT)
        hp.wait_for_function("window.ArgusModel && ArgusModel.isReady() && document.querySelector('.hm-date')", timeout=5000)
        hp.wait_for_timeout(300)

        check(hp.locator(".hm-num").inner_text() == "21" and hp.locator(".hm-wd").inner_text() == "周一",
              "报头显示衬线大日期 21 与周一", (hp.locator(".hm-num").inner_text(), hp.locator(".hm-wd").inner_text()))
        wk_text = hp.locator(".hm-wk").inner_text()
        wk_size = hp.locator(".hm-wk").evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
        check("第 17 周" in wk_text and "单周" in wk_text and wk_size >= 14, "周次文字为「第 17 周 · 单周」且字号放大到 14px", (wk_text, wk_size))
        eng = hp.locator(".hm-eng").inner_text()
        check("MONDAY" in eng and "DEC 21" in eng and "WINTER" in eng, "英文刊头随日期变化", eng)
        seal = hp.locator(".hm-seal").inner_text()
        seal_mode = hp.locator(".hm-seal span").evaluate("el => getComputedStyle(el).writingMode")
        check(seal == "今日" and seal_mode.startswith("vertical"), "竖排「今日」朱印", (seal, seal_mode))

        check(hp.locator(".hm-trow").count() == 4, "今天显示 4 条目录式条目")
        check(hp.locator(".hm-ttl").all_text_contents() == ["完成网上教研", "带咖啡薄荷糖", "做鞋柜", "买热饮料"], "今天条目按优先级与时间排序且标题正确")
        check(hp.locator(".hm-no").all_text_contents() == ["01", "02", "03", "04"], "今天条目带 01–04 编号")
        check(hp.locator(".hm-trow.imp").count() == 1 and hp.locator(".hm-trow").first.locator(".hm-mark").inner_text() == "重要",
              "重要事项显示朱红编号与「重要」标记")
        metas = hp.locator(".hm-trow .hm-meta").all_text_contents()
        check(metas == ["截止", "15:00 · 截止", "到场", "截止"], "右侧元信息显示截止/到场与时间", metas)

        check(hp.locator(".hm-rday").count() == 7, "周尺完整展示 7 天")
        tick_counts = hp.locator(".hm-rday").evaluate_all("els => els.map(e => e.querySelectorAll('.hm-rt i').length)")
        check(tick_counts == [4, 4, 0, 1, 1, 0, 0], "周尺刻度按每日可见事项数计数（22 日 4 件）", tick_counts)
        check(hp.locator(".hm-rday.today .hm-rd").inner_text() == "21", "周尺今天用朱红标出")

        fdates = hp.locator(".hm-fdate b").all_text_contents()
        check(fdates == ["22", "24", "25"], "接下来只展开有安排的三天", fdates)
        f_counts = hp.locator(".hm-fday").evaluate_all("els => els.map(e => e.querySelectorAll('.hm-fitem').length)")
        check(f_counts == [4, 1, 1], "未来日程：22 日 4 件全部展示，24/25 各 1 条", f_counts)
        check(hp.locator(".hm-fmore").count() == 0 and hp.locator(".hm-fcompact").count() == 0, "较早日期在预算内不再折叠，全部展示 4 条")
        f0 = hp.locator(".hm-fday").first
        check(f0.locator(".hm-ftime").first.inner_text() == "19:00" and f0.locator(".hm-mark").first.inner_text() == "重要",
              "未来日程显示时间与重要标记")
        later_txt = hp.locator(".hm-later").inner_text()
        check("以后" in later_txt and "1 月 1 日" in later_txt and "信用卡还款" in later_txt and "1 件" in later_txt,
              "以后行汇总最近一件与总件数", later_txt)

        # V3.6.1 上下安全区铺满
        chrome = hp.evaluate("""() => ({
          tc: document.querySelector('meta[name="theme-color"]').content,
          appPadT: getComputedStyle(document.getElementById('app')).paddingTop,
          appPadB: getComputedStyle(document.getElementById('app')).paddingBottom,
          appBg: getComputedStyle(document.getElementById('app')).backgroundColor,
          before: getComputedStyle(document.body, '::before').display,
          homeH: Math.round(document.querySelector('.home').getBoundingClientRect().height),
          vh: window.innerHeight
        })""")
        check(chrome["tc"] == "#F8F5EC" and chrome["appPadT"] == "0px" and chrome["appPadB"] == "0px",
              "V3.6.1：主界面 #app 无上下留白且状态栏色为纸色", chrome)
        check(chrome["appBg"] == "rgb(248, 245, 236)" and chrome["before"] == "none" and chrome["homeH"] == chrome["vh"],
              "V3.6.1：纸面从状态栏铺到屏幕底（无白条）", chrome)
        sb = hp.evaluate("document.querySelector('meta[name=\"apple-mobile-web-app-status-bar-style\"]').content")
        check(sb == "black-translucent", "V3.6.2：状态栏为沉浸式 black-translucent", sb)

        notice = hp.evaluate("""() => {
          const txt = "各位班主任，2026年度“夕阳情”奖学金开始申请发放了。具体要求如下：\\n一、奖励对象：公办义务教育阶段学校中品学兼优或在某一方面有突出表现的家庭困难学生。\\n二、奖励办法\\n获奖学生每人按300元标准发放奖学金，并颁发荣誉证书。\\n\\n请班主任于24日-28日前，上报申请学生情况，学校将张榜公示，并利用学期结业式对获奖学生进行颁奖表彰。";
          const r = parseAllDetail(txt, new Date(2026, 11, 24), {});
          return {n: r.tasks.length, title: r.tasks[0] && r.tasks[0].title, date: r.tasks[0] && r.tasks[0].date,
                  anchor: r.tasks[0] && r.tasks[0].anchor, cat: r.tasks[0] && r.tasks[0].category, left: r.leftovers.length};
        }""")
        check(notice["n"] == 1 and notice["title"] == "上报申请学生情况" and notice["date"] == "2026-12-28"
              and notice["anchor"] == "due" and notice["cat"] == "班务" and notice["left"] == 0,
              "V3.6.3 评优通知整段只解析出 1 条「上报申请学生情况」", notice)

        check(hp.locator(".hm-todo .n").inner_text() == "3", "底部待办显示未完成数量")
        check(hp.locator(".hm-ph").inner_text() == "记一件事" and hp.locator(".hm-caret").count() == 1, "底部纸槽显示输入提示与光标")
        dock_acts = hp.evaluate("Array.from(document.querySelectorAll('.bottom [data-act]')).map(x => x.getAttribute('data-act'))")
        check(dock_acts == ["openTodos", "openPaste"], "纸槽内先待办后输入", dock_acts)

        # 交互：周尺日期、以后行、今日条目
        hp.locator(".hm-rday").nth(1).click()
        hp.wait_for_timeout(200)
        check(hp.locator("#sheet-root .stitle").count() == 1 and hp.locator("#sheet-root .stitle").inner_text() == "12月22日 周二",
              "点周尺日期打开当天日程", hp.locator("#sheet-root .stitle").all_text_contents())
        check(hp.locator("#sheet-root .tr").count() == 4, "当天日程列出全部 4 件（不受主页折叠影响）")
        hp.locator("#sheet-root .sclose[data-act=\"closeSheet\"]").first.click()
        hp.wait_for_timeout(150)
        hp.locator(".hm-later").click()
        hp.wait_for_timeout(200)
        check(hp.locator("#sheet-root .stitle").inner_text() == "以后的安排" and "信用卡还款" in hp.locator("#sheet-root").inner_text(),
              "点以后行查看全部以后安排")
        hp.locator("#sheet-root .sclose[data-act=\"closeSheet\"]").first.click()
        hp.wait_for_timeout(150)
        hp.locator(".hm-trow").first.click()
        hp.wait_for_timeout(200)
        check(hp.locator("#e_title").count() == 1 and hp.locator("#e_title").input_value() == "完成网上教研", "点今日条目进入任务编辑")
        hp.locator('#sheet-root [data-act="editorBack"]').click()
        hp.wait_for_timeout(180)
        check(hp.locator("#sheet-root .sheet").count() == 0, "编辑返回后回到主页")

        # 主题：默认蓝纸底 vs 浅粉色 token
        bg_blue = hp.locator(".home").evaluate("el => getComputedStyle(el).backgroundColor")
        go_blue = hp.locator(".hm-go").evaluate("el => getComputedStyle(el).backgroundColor")
        hp.evaluate("state.settings.theme='pink'; applyTheme();")
        hp.wait_for_timeout(120)
        check(hp.evaluate("document.querySelector('meta[name=\"theme-color\"]').content") == "#FBF3F6" and hp.evaluate("getComputedStyle(document.getElementById('app')).backgroundColor") == "rgb(251, 243, 246)",
              "V3.6.1：浅粉主题下状态栏与 #app 同步为粉纸色")
        bg_pink = hp.locator(".home").evaluate("el => getComputedStyle(el).backgroundColor")
        go_pink = hp.locator(".hm-go").evaluate("el => getComputedStyle(el).backgroundColor")
        check(bg_blue != bg_pink and bg_blue == "rgb(248, 245, 236)" and bg_pink == "rgb(251, 243, 246)",
              "默认暖纸与浅粉主题使用各自纸底", (bg_blue, bg_pink))
        check(go_blue != go_pink and go_blue == "rgb(207, 70, 40)" and go_pink == "rgb(212, 87, 135)",
              "强调色随主题切换（朱红 / 玫红）", (go_blue, go_pink))
        hp.evaluate("state.settings.theme='blue'; applyTheme();")
        hp.wait_for_timeout(80)
        check(hp.evaluate("document.querySelector('meta[name=\"theme-color\"]').content") == "#F8F5EC", "切换回默认蓝后状态栏色恢复")

        # 窄屏 320：不横向溢出
        hp.set_viewport_size({"width": 320, "height": 700})
        hp.wait_for_timeout(150)
        ov = hp.evaluate("({doc: document.documentElement.scrollWidth, win: window.innerWidth, home: document.querySelector('.home').scrollWidth, date: document.querySelector('.hm-date').scrollWidth - document.querySelector('.hm-date').clientWidth})")
        check(ov["doc"] <= ov["win"] and ov["home"] <= ov["win"] and ov["date"] <= 1, "320px 窄屏无横向溢出", ov)
        check(len(hp_errs) == 0, "V3.6 主页流程无页面错误", hp_errs[:3])
        home_ctx.close()

        # 6) 全流程无 JS 报错
        check(len(errs) == 0, "全流程无页面错误", errs[:3])
        b.close()
    srv.shutdown()
    failed = [r for r in results if not r[0]]
    print("=" * 40)
    print("E2E：%d 通过 / %d 失败" % (len(results) - len(failed), len(failed)))
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
