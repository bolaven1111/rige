# 日格 Argus 4.1.0 交付报告

> 应用版本：**V4.1.1** / 模型号 **Argus 4.1.0**（守卫 Guard + mini 1770K，1,773,858 参数，int8 约 1.77 MB）
> 交付时间：2026-12-27（V4.1.1 大爆炸词块切分升级；V4.1.0 教师专项 1000 条 × mini 1770K 重训；V4.0.4 编辑页下拉与主页排程；V4.0.3 修复 iOS 键盘遮挡粘贴框；V4.0.0 架构与 P0/P1/P2 内容见下文）
> 约束遵守：纯本地、零联网、零第三方运行时依赖、ES5 风格、既有任务字段与备份格式兼容

---

## 1.0.4 V4.1.0 教师专项 1000 条与 mini 1770K

- **语料**：接入用户提供的 `todo_dataset_teacher_1000`（1000 条教师工作专项任务，含 200 条复合句、截止型 90、周期型 60、模糊时段 55、隐式时间 50；覆盖班级管理、家校沟通、学科组务、班级活动、教务行政、作业批改、课堂教学、培训研修等 30+ 类别）。自研预处理脚本 `tools/prep_teacher_data.py` 将其转成逐字 BIO：`teacher_all/teacher_train/teacher_eval/teacher_clauses/teacher_negatives`；标注质检 1000/1000 的 `time_raw` 逐字被 DATE/TIME 覆盖、0 条缺 CORE/PLACE、0 条缺时间；按 `time_type` 分层 800 训练 / 200 严格留出。
- **模型扩容（1.63×）**：新 profile `ultra6`，参数量 **1,773,858**（权重 1,771,729；1090K 为 1,089,874），int8 约 1.77 MB，`argus-model.js` 2,436,484 字节（约 2.38 MB）。结构：M1 字符嵌入 96 维、三尺度卷积 320 通道（k=1/3/5，max+mean 池化）、FC 480；M2 字符嵌入 64 维、三层 224 通道空洞卷积（dil=1/2/4，末层残差）；LM 头不变。训练 14+14 epochs、数据 ~28031 条 M1 / ~23676 条 M2，耗时约 259 秒。
- **教师留出集（200 条，未参与训练）**：

| 指标 | 1090K 基线 | 1770K（800 训练 / 200 留出） |
| --- | --- | --- |
| M1 任务判定率 | 97.5% | **100%** |
| M1 pTask 均值 | 0.8815 | **0.9168** |
| M1 ≥0.85 高置信率 | 83.5% | **97.0%** |
| M2 span F1 | 0.8177 | **0.9979**（P 0.9968 / R 0.9989） |
| PLACE F1 | 0.7745 | **0.9961** |
| CORE F1 | 0.6066 | **0.9961** |
| DATE / TIME F1 | 0.9908 / 0.9640 | **1.0 / 1.0** |
| 逐字标签一致率 | 0.9439 | **0.9991** |

- **最终部署版**（并入全部 1000 条教师数据重训，`--teacher-data all`）：合成测试 M1 acc **0.9942** / macro-F1 **0.9927**；M2 span F1 **0.9769**（1090K 0.9635），逐槽 DATE 0.9704 / TIME 0.9756 / PLACE 0.9660 / CORE 0.9837；V4 文档级 OOD（420 条）exec F1 **1.0**、M2 **0.9886**（1090K 0.9536）、DATE 0.9791 / CORE 1.0；教师 eval 200 条全量训练后 1.0（不作泛化口径，泛化看上方留出表）。留出版指标另存 `tools/model_metrics_teacher_holdout.json`。
- **版本号**：本次模型更新，**模型号 Argus 升至 4.1.0**，mini 命名 **mini 1770K**（内部标识 `argus-mini-1770k`，预缓存 `?v=1770k`）；**应用版本 V4.1.0**，`sw.js` 缓存 `rige-pwa-v4-1-0`。
- **语料回归**：按要求删除既有困难样例 **CH012**（suite5 60→59 条），`tests/run_corpus7.js` 现 **684 / 684** 全过；其余回归：解析 157/157、模型 73/73、V4 118/118、E2E 104/104。
- **来源声明**：教师数据集为用户提供，预处理/派生负例/训练均为自研；未复制任何开源代码或语料。

---

## 1.0.5 V4.1.1 大爆炸词块切分升级

- **问题**：大爆炸「点词块拼标题」的 `segment()` 原为单字/词表最长匹配，未登录字凑满 4 字就硬切，虚词和日期也单独成块；教师 1000 条标题中单字块占 29.1%、平均长度 1.89 字，正文单字块占 45.2%，出现「员教学视」「接黑板」「因病缺」等碎片。
- **方案（三层，先规则后模型）**：
  1. 自研两域词表（教育教学 + 生活家务约 1500 词）替换原单字混杂词表；DP 最长匹配优先完整词；
  2. 虚词（的/了/在/把/和/请/各位/记得/顺便等）与纯日期/时间（明天/周五前/12月29号/下午2点/3点/半小时等）整段剔除，不再进入词块；
  3. 未登录字不再 4 字硬切，按 2–3 字成组；后缀（表/单/室/课/组/会/角…）与前缀称谓（王+主任）自动合并；`周一至周五` 之外的周几一律按时间处理；接入 mini 的 M2 输出：`PLACE` 跨度 2–4 字可整块成词块，`DATE/TIME` 跨度整段丢弃，模型未就绪时仍由规则单独工作。
- **效果（教师 1000 条标题 / 正文，模型关闭的纯规则口径）**：

| 指标 | V4.1.0 基线 | V4.1.1 |
| --- | --- | --- |
| 标题平均词块长度 | 1.89 字 | **2.16 字** |
| 标题单字词块占比 | 29.1% | **2.3%** |
| 标题超过 4 字词块 | 0%（但有 4 字硬切碎片） | **0%** |
| 正文平均词块长度 | 1.86 字 | **2.15 字** |
| 正文单字词块占比 | 45.2% | **11.6%** |
| 虚词块占比（正文） | 15.8% | **0%** |

- **改动**：`index.html` 重写 `segment()` 并新增 `SEG_WORDS/SEG_GLUE_*/segCjk/segMergeSingles/segAttachSuffix/segModelSpans`；应用版本 **V4.1.1**，`sw.js` 缓存 `rige-pwa-v4-1-1`；模型号 Argus 4.1.0 与 `argus-mini-1770k` 不变。新增 `tests/run_chunks_tests.js`（23 条）；回归：解析 157/157、模型 73/73、V4 118/118、词块 23/23、E2E 106/106、语料 684/684。
- **说明**：用户补充的“模型分词头”列为后续项：先用规则+mini 现成跨度解决大头，若仍有动作/对象边界错误，再按 V4.2.0 评估给 mini 加共享编码器的分词头（需另建 200–300 条金标）。

---

## 1. 一句话总结

按 V4「**候选—裁决**」架构完成三阶段改造：**P0** 修掉“当天截止过零点消失”“区间日期取错端”“责任人误吞词”等正确性问题；**P1** 重写日期区间/时长/重复/节次/责任人/标题抽取，引入文档类型与句角色过滤，让“夕阳情奖学金”这类长通知收敛为 1 张卡、会议纪要多任务准确成卡、问句与背景句不再误报；**P2** 将端侧模型扩到 **mini 1090K（1,089,874 参数，int8 约 1.09 MB）**，新增 420 条文档级 OOD 评测集（纯自写模板），并接入“模型否决”机制对低置信规则卡降级为待复核。

所有代码、语料生成模板与提示词均为**自研**，未复制任何开源项目代码或语料；参考的开源项目仅用于确认“文档级角色过滤 + 候选/裁决分离”的通用设计思路（许可证核验与来源声明见第 7 节）。

---

## 1.0.3 V4.0.4 编辑页下拉与主页排程

- **编辑页抓手拖不动**：根因是编辑弹层高 95dvh，顶部落在屏幕安全区内（iPhone 刘海机型状态栏约 47–59pt），抓手正好被状态栏手势区拦截。现在所有弹层顶部让出 `env(safe-area-inset-top)` 与 12px 间距，编辑页高度按 `min(95dvh, 100dvh - --kb - 安全区 - 12px)` 计算，抓手落在可触摸区域；抓手左右热区扩到 ±48px，标题栏空白处（非按钮）也能按住下拉关闭；同时压缩了编辑页字段间距与备注最小高度。
- **主页「接下来」排程**：去掉每天 3 条的硬上限，改为 8 行预算。按日期从早到晚依次整组完整展示（刚好超出预算的那一天也完整列出），预算用尽后较晚日期压缩成一行摘要「N 件 标题1、标题2…」，点开仍进当天全部日程。例：28 日 4 件全部展示，31 日照常展示；更晚的多任务日只占一行。
- 本次仅改界面：应用版本 **V4.0.4**（缓存 `rige-pwa-v4-0-4`），模型号 Argus 4.0.0 / mini 1090K 未改动。

---

## 1.0.2 V4.0.3 键盘遮挡修复

- **根因**：iOS 键盘弹出时可能不缩 `window.innerHeight`，而是把可视视口平移（`visualViewport.offsetTop` 增大）。原来的 `kb = innerHeight - vv.height - vv.offsetTop` 把平移量又减了回去，算出键盘高度为 0；同时 V4.0.1 加的 `scrollTo(0,0)` 还在和 Safari 的自动平移对抗，导致弹层停在布局视口底部、被键盘整块盖住。
- **修法**：弹层改为按 visualViewport 的真实矩形定位——新增 `html.kb-open #sheet-root` 固定层，`height: var(--vvh)` + `translateY(var(--vvt))`，`.sheet` 在层内 `position:absolute; bottom:0`，底部始终贴住键盘上沿；编辑弹层在键盘态占满可视高度。删掉 `scrollTo(0,0)` 强制回顶，监听 `visualViewport` 的 `resize`/`scroll` 与 focusin/focusout/旋转实时同步。
- 本次仅改界面，应用版本升至 **V4.0.3**（缓存 `rige-pwa-v4-0-3`）；模型号 Argus 4.0.0、mini 1090K 均未改动。

---

## 1.0.1 V4.0.2 界面细节修正与模型号口径

- **右滑返回白边与闪动**：侧滑返回时垫在下方的主页视差层改为完整铺满上下安全区（`#edge-underlay.edge-home` 去掉 `data-view=home` 之外的 #app 安全区 padding 与 `body::before` 顶条），底色同步纸色/浅粉；返回提交时先切回主页再移除垫层，不再出现“白边 → 无白边”的闪动。
- **底部输入框上移**：新增 `syncKeyboardInset()`，用 `visualViewport` 计算键盘遮挡高度写入 `--kb`，底部 `.sheet`（含编辑弹层）只按键盘高度锚定，并锁住整页滚动；输入文字过程中弹层不再随 Safari 视口平移而上移。
- **主页灰字**：删除“今天空着”右侧的“写一件，或从收件箱排进来”，以及“接下来”右侧的“本周余下”，只保留主标题。
- **版本号与模型号**：应用版本升至 **V4.0.2**（`sw.js` 缓存 `rige-pwa-v4-0-2`）；模型号保持 **Argus 4.0.0** 不变——模型号就是 Argus，包含守卫 Guard 与 mini 两部分，任一升级才提升 Argus 版本号；mini 不再叫 0.4 / 0.5，统一以参数量命名为 **mini 1090K**（权重未变，内部标识 `argus-mini-1090k`，预缓存 `?v=1090k`）。设置页“关于”为「版本与更新记录 → V4.0.2」与「模型档案 → Argus 4.0.0」；模型档案页按 Argus 版本记录守卫与 mini 的共同演进。
- 回归：`run_tests.js` 150/150、`run_model_tests.js` 73/73、`run_v4_tests.js` 118/118、`e2e_browser.py` 104/104 全部通过。

---

## 2. P0 正确性修复

| 问题 | 修复前 | 修复后 |
| --- | --- | --- |
| 当天截止任务在 00:00 后消失 | `d.date.getTime() < base.getTime()` 把当天 00:00 当过去 | 统一 `isPastDay(date, base)` 按本地日历日 `fmtYMD` 比较；当天的截止/会议在当天任意时刻都保留 |
| “24日-28日前”只取起点或误判 | `parseDate` 只返回单个日期 | `parseDateRange` 返回 `{start,end,range:true}`；带“前/之前/截止”取结束端并保留 `startDate`（如 `startDate=2026-12-24, date=2026-12-28`），无截止词取起始端（运动会 10-29—30 → 10-29） |
| “本周内/下周内” | 解析成“本周/下周”周一或当天 | 统一归到该周周日为截止并带起始端 |
| 纯时长句“开一个小时”被当成第二张卡 | 单独成卡或丢时长 | `parseDuration` 解析时长（半小时=30、一个半小时=90、45分钟、两小时=120），`isDurationOnlyClause` 把纯时长片段挂到上一张卡 `duration` 上 |
| 问句成卡 | “下周三下午几点开会？”被拆成待办 | 分句保留 `？/?` 尾标，`isTaskishLegacy` 遇问号直接排除 |
| 会议纪要里的校方后续/金额条款成卡 | “学校将张榜公示”“每人按 N 元标准发放”各自成卡 | `classifyDocType` + `classifyClauseRole` + `isNoticePolicyClause` 按句角色过滤 `school_followup/amount/policy/recipient`；`school_followup` 需校方后接“将/会/于+日期”等强信号才判 |
| “各位班主任，明天降温……；具体安排按学校通知执行” | 输出 1 张卡「安排按学校通知执行」（“具体”被当成责任人） | 责任人停用词扩充（具体/相关/有关/及时/统一/另行/认真/严格…），“按…执行/落实”套话在守卫层与开放层同时排除；结果 0 卡、0 残片 |

---

## 3. P1 解析器重写与能力扩展

- **文档类型与句角色**：`classifyDocType` 区分 notice / meeting / chat / reminder / general（长度 >24 判为通知）；`classifyClauseRole` 区分 policy / amount / school_followup / recipient / action / question / chat / background，先按角色过滤再做任务判定。
- **责任人抽取**：`extractAssignee` 识别句首 2–3 字姓名 +（负责/牵头）+ 行动动词；停用词与含时间字的名字排除。责任人行动项强制保留（避免“意图+日期”未出现时被守卫漏掉），写入 `assignee` 且不继承上一张卡的日期；“负责/牵头”前缀被消费、不进标题。
- **时长 / 重复 / 节次**：`parseRecurrence` 支持每周一、每两周的周三、每天、每月 5 号、工作日等，落地为 `repeat` 对象 `{freq,interval,byDay,byMonthDay,text}`；`parseSectionNote` 把“第三节课”写入 `timeNote`，`parseTime` 不再伪造 09:50。
- **标题抽取**：新增 `v4TitleOf` / `v4SpanTitle`，从强动词起切分标题，动词前仅允许称呼/日期/时间/地点/情态白名单，否则回退；剥离内嵌相对日期与提示词；`finalizeTitle` 统一收尾；“召开家长会/教研会”升级；“逾期不报/后果自负”尾巴裁剪。
- **通知正文多任务**：`parseNotice` 中若全文含“姓名+负责/跟进/整理…”行动项，去字段行后按 `parseMulti` 处理，且不继承会议日期。
- **准备动作伴生卡**：`addPrepCompanions` 对“提前准备发言材料”类句子生成“备发言材料”子卡（仅当主事件带 `occur` 语义）。
- **新字段**：`duration`、`timeNote`、`assignee`、`startDate`、`needsReview`、`repeat`；`sanitizeImportedTask` 同步兼容清洗，旧备份可导入。

验收探针（12 条真实场景 × 00:00/10:00/23:00 三个时刻解析完全一致）：

- 夕阳情奖学金通知：1 张卡「上报申请学生情况」，`date=2026-12-28`、`startDate=2026-12-24`、`category=班务`、`anchor=due`。
- 多任务通知：3 张卡（召开家长会、`timeNote=第三节课`、`time=null`）。
- 会议纪要：3 张责任人卡（张三/李四/王五）。
- 选课通知：1 张卡「完成课后服务选课」。
- 时长句：`duration=60`；每周一：`repeat.freq=weekly`。

---

## 4. P2：mini 1090K 与文档级评测

### 4.1 模型规模与结构

- 新 profile `ultra5`：`dim1=72, ch1=240, fc1=384, pool=maxmean, dim2=48, ch2=176, dils=[1,2,4], residual`。
- 参数量 **1,089,874**（权重参数 1,088,225），int8 约 1.09 MB；`argus-model.js` 1,516,896 字节（约 1.52 MB）。
- 训练：`--profile ultra5 --user-data all`（含 V4 文档级合成数据 2,600 条训练 / 420 条评测），耗时约 132 秒。
- 运行时版本常量：`ARGUS_MODEL_VERSION="argus-mini-1090k"`；`sw.js` 预缓存 `./argus-model.js?v=1090k`，缓存名 `rige-pwa-v4-0-4`。

### 4.2 指标（量化后）

| 评测集 | 指标 | 结果 |
| --- | --- | --- |
| 合成测试集 M1 | acc / macro-F1 | 0.9942 / 0.9925 |
| 合成测试集 M2 | span F1 | 0.9635 |
| 合成测试集 M2 逐槽 | DATE / TIME / PLACE / CORE | 0.939 / 0.9939 / 0.9467 / 0.9821 |
| 逐字标签一致率 | token acc | 0.9945 |
| V4 文档级 OOD（420 条，纯自写模板） | exec 二分类 F1 | 1.0（P/R=1.0） |
| V4 文档级 OOD | M2 span F1 | 0.9536 |
| V4 文档级 OOD 逐槽 | DATE / CORE | 0.9099 / 0.998 |

V4 文档级合成数据由 `tools/gen_v4_doc_data.py` 生成（自写模板，无外部语料）：训练 2,600 / 评测 420，类别覆盖 action 34%、meeting 14%、followup 10%、policy 9%、chat 11%、amount 6%、preamble 5%、jielong 5%、question 6%。

### 4.3 否决机制（模型参与裁决）

- `argusModelAssist` 对非 `high` 规则卡调用 `predictM1`；当 `pTask < 0.30 && (1-pTask) >= 0.70` 且无 `date/time`、无强祈使动词时，标记 `_argus={tier:"mid", why:["mini 否决…"], veto:true}` 并设置 `needsReview=true`（**不删除**，保留给用户复核）。
- `high`（守卫命中）永不被否决；mini 补位仍只处理 leftovers，不干扰规则层高置信结果。

---

## 5. 文档级金标与回归结果

| 测试/评测 | 覆盖内容 | 结果 |
| --- | --- | --- |
| `tests/run_tests.js` | 解析器单元测试（含 V4 新增字段与回归） | **157 / 157** 通过 |
| `tests/run_model_tests.js` | 模型补位与影子测试、版本/缓存/体积断言 | **73 / 73** 通过 |
| `tests/run_v4_tests.js` | V4 新能力：时态不变量、时态矩阵、角色/裁决、文档级金标、模型 OOD 抽样、否决三态 | **118 / 118** 通过 |
| `tests/e2e_browser.py` | 浏览器端到端（版本显示、模型加载、主流程） | **104 / 104** 通过 |
| `tests/run_corpus7.js` | 七套历史语料回归（684 条；已移除 CH012） | **684 / 684** 通过 |
| `tests/gold_docs_v4.json` | 30 篇文档级金标（通知/纪要/聊天/生活等） | 任务 F1 **1.000**、precision 1.000、recall 1.000、误成卡率 **0**、残片 **0** |

---

## 6. 改动文件清单（相对 V3.6.3）

- `index.html`：V4 S0.5 时态/区间/时长/重复/角色/责任人/标题辅助块；`parseDate` / `parseTime` / `parseActionDate` / `cleanTitleFallback` / `isTaskishLegacy` / `stripTimeText` / `openLayerExclude` / `parseMulti` / `parseNotice` / `addPrepCompanions` / `recordLeftover` / `argusModelAssist` / `sanitizeImportedTask` / 版本常量与日志更新。
- `sw.js`：缓存名 `rige-pwa-v4-0-0`、预缓存模型 `?v=1090k`。
- `argus-model.js`：mini 1090K 导出文件（1,516,896 字节）。
- `tools/train_model.py`：新增 `ultra5` / `ultra6` profile、V4 文档数据与教师 1000 条并入训练/评测、新增 `v4_doc_eval` / `teacher_eval` 指标输出。
- `tools/prep_teacher_data.py`：新增，教师工作专项 1000 条 → BIO 训练/评估/子句/负例（自研）。
- `tools/data/teacher_1000.jsonl`、`teacher_all/train/eval/clauses/negatives.jsonl`：新增教师语料。
- `tools/model_metrics_teacher_holdout.json`：1770K 在教师 200 条留出集上的指标留档。
- `tools/gen_v4_doc_data.py`：新增，V4 文档级合成数据生成器（自写模板）。
- `tools/data/v4_train.jsonl` / `v4_eval.jsonl`：新增，V4 文档级训练与评测数据。
- `tools/model_metrics.json` / `model_raw.npz` / `model_fixtures.json`：1090K 模型训练产物覆盖。
- `tests/run_v4_tests.js`、`tests/gold_docs_v4.json`：新增 V4 专项测试与金标。
- `tests/run_tests.js`、`tests/run_model_tests.js`、`tests/e2e_browser.py`：版本与断言更新。
- `argus-4.0.diff` / `argus-4.0.1.diff` / `argus-4.0.2.diff` / `argus-4.0.3.diff` / `argus-4.0.4.diff` / `argus-4.1.0.diff` / `argus-4.1.1.diff`：各版本相对 V3.6.3 的最新完整补丁。

---

## 7. 开源项目借鉴与许可证声明

设计阶段检索了 GitHub 上仍活跃维护、许可证明确的同类项目（如中文时间表达式解析、文档级日程抽取类项目），仅比较其架构取舍与已知问题（例如“全文逐句独立判定导致通知条款泛滥”“时区/日界处理不一致”“模型缺乏文档级上下文”）。

- **未复制任何开源项目代码、模型权重或语料**；本版所有新增解析函数、合成数据模板、测试用例均为自研实现。
- 因此本项目不引入任何第三方许可证依赖；原有纯本地、零联网、零第三方运行时依赖的约束保持不变。
- 若后续确需引入外部实现，将先核验许可证兼容性并在本节补充来源与许可证全文。

---

## 8. 升级与验证说明

- 版本号：`APP_VERSION="V4.0.0"`、`ARGUS_VERSION="4.0.0"`、`ARGUS_MODEL_VERSION="mini 1090K"`。
- 升级后首次打开会更新 Service Worker 缓存至 `rige-pwa-v4-0-0`；设置页版本日志新增「V4.0.0 / Argus 4.0.0」条目。
- 线上验证项：设置页显示 V4.0.0 与 4.0.0；控制台/状态显示「已加载 mini 1090K」；旧任务备份导入后新字段不报错。
