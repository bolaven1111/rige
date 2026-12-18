# 日格 Argus 3.3 优化交付报告

> 版本：应用 **V3.3.2** / 解析引擎 **Argus 3.3.2** / 守卫 **Guard** / 端侧模型 **mini（argus-mini-0.4，969,474 参数）**
> 交付时间：2026-12-18
> 约束遵守：纯本地、零联网、零第三方运行时依赖、ES5 风格、无新增用户可见分类、既有任务字段与备份格式兼容

---

## 1. 一句话总结

用用户提供的 **1000 条真实任务语句**（含时间/地点/标题/子任务/周期标注）对 mini 做了一轮深度优化：模型从 0.3 的 39 万参数扩到 0.4 的 **约 97 万参数**（int8 权重 967,905 字节，`argus-model.js` 约 1.32 MB），结构改为**显式字符词表 + maxmean 池化 + 三层空洞卷积残差**。同时在 App 内打通**反馈闭环**：手动建卡、改标题、取消高置信误报都会记成本地训练反馈，可一键导出 JSONL，经脚本转换后自动并入下一轮重训。

**留出 200 条真实句**（训练时完全未见）：M1 任务判定 **100%**、M2 槽位 span F1 **99.17%**、逐字准确率 **99.6%**；**全量 1000 条**（发布模型）：时间原文完整覆盖 **100%**、地点 **100%**、核心 **100%**，逐字标签一致 **98.8%**。

---

## 1.4 V3.3.2 热修复：模型加载自愈

部分设备在 3.3.1 升级过渡期（旧 Service Worker 尚未被替换、或脚本请求瞬时失败）出现“未加载 mini 权重”。3.3.2 增加两层自愈：
- `index.html`：模型脚本加载失败或加载到的版本不是 `argus-mini-0.4` 时，自动以 `argus-model.js?refresh=N-时间戳` 重新拉取（最多 2 次），成功后立即刷新设置/影子面板；
- `sw.js`：缓存名升至 `rige-pwa-v3-3-2`，预缓存改为逐项 `precacheOne` 容错（优先 `cache:"reload"`，不支持的浏览器回退普通请求），单个资源失败不再导致新 Service Worker 安装失败。
- 已用浏览器拦截首轮模型请求验证：自动重试 `refresh=1` 并成功加载 `argus-mini-0.4`（969,474 参数）。

---

## 1.5 V3.3.1 热修复：模型缓存错配

V3.3.0 上线后，部分已安装 PWA 的设备出现“应用显示 V3.3.0，但设置页仍显示已加载 argus-mini-0.3”的现象。原因是旧 Service Worker 对同 URL 的 `argus-model.js` 走缓存优先，且浏览器 HTTP 缓存（GitHub Pages 静态资源 max-age=600）在 SW 安装预缓存时返回了旧权重。

修复：
- `index.html` 改为 `<script defer src="./argus-model.js?v=0.4.0">`，模型权重使用带版本号的独立 URL，彻底绕开旧缓存；
- `sw.js` 缓存名升至 `rige-pwa-v3-3-1`，`APP_SHELL` 预缓存带版本号的模型地址，并在 `install` 阶段用 `cache: "reload"` 强制绕过 HTTP 缓存拉取新文件；
- 版本号升至 V3.3.1 / Argus 3.3.1；模型本身未变，仍是 `argus-mini-0.4`。

已安装旧版的设备：重开一次页面让新 Service Worker 接管，再刷新一次即可看到「已加载 argus-mini-0.4」。

---

## 2. 交付物清单

| 文件 | 说明 |
| --- | --- |
| `index.html` | 可直接部署的应用（V3.3.2 / Argus 3.3.2 / mini 0.4 / 反馈闭环） |
| `sw.js` | 缓存版本 `rige-pwa-v3-3-2`，预缓存 `argus-model.js?v=0.4.0`（逐项容错） |
| `argus-model.js` | 端侧模型权重 `argus-mini-0.4`（约 1.32 MB，969,474 参数，int8 量化，零联网） |
| `argus-3.3.diff` | 相对 V2.0.5 基线的完整补丁 |
| `tools/prep_user_data.py` | 1000 条任务句 → 训练/留出/复合句/派生负例（含槽位 span 自动对齐） |
| `tools/feedback_to_training.py` | App 导出反馈 JSONL → 训练语料（`feedback_clauses.jsonl` / `feedback_shadow.jsonl`） |
| `tools/eval_user_dataset.js` | 在 1000 条真实任务句上离线评估 mini（M1 + 槽位 + 逐字 F1 + 分 time_type） |
| `tools/train_model.py` / `export_model.py` | 0.4 架构训练、量化、JS 权重导出（`--profile ultra`） |
| `tests/run_tests.js` | 127 条解析器 + 学习 + 种子回归 |
| `tests/run_model_tests.js` | 73 条模型/补位/影子/反馈闭环专项测试 |
| `tests/e2e_browser.py` | 47 条真实浏览器端到端检查 |
| `tests/run_corpus7.js` + `tests/corpus7/` | 七套历史语料（685 条）回放判分 |
| `tools/model_metrics.json` / `model_metrics_holdout.json` | 发布模型 / 留出模型训练指标 |
| `REPORT.md` | 本报告 |

部署仍只需把 `index.html`、`sw.js`、`argus-model.js` 三个文件一起覆盖；备份格式未变，可直接沿用。

---

## 3. 本轮做了什么

### 3.1 真实任务句数据（`tools/prep_user_data.py`）

用户提供的 1000 条语句全部带结构化标注：`time_raw / time_type / location_raw / title / subtasks / recurrence` 等。

| time_type | 条数 | time_type | 条数 |
| --- | ---: | --- | ---: |
| absolute | 493 | fuzzy | 55 |
| relative | 252 | implicit | 50 |
| deadline | 90 | recurring | 60 |

处理流程：
1. **时间/地点字面定位**：`time_raw` 1000/1000 在原文中字面出现，按词表拆成 DATE / TIME；地点用原文 + 规范化变体（去“公司/小区/孩子/门店”等前缀、交警大队→交警队等）定位；
2. **核心 span 对齐**：遮蔽时间/地点/句尾提醒（“别又忘了”）后，按标题动作取剩余最长连续片段；专门处理“还在/在健身房上瑜伽课/还信用卡/把材料交到教务处”等边界；
3. **复合句拆解**：400 条含 `subtasks` 的句子按子句切分，每个子任务分别对齐时间/地点/核心，按顺序向后匹配；
4. **派生负例 1,896 条**：把任务句改写成过去完成（“昨天…了。”）、疑问（“明天…吗？”）、假设（“要是…就好了。”），补 M1 非任务边界；
5. **留出划分**：按 `time_type` 分层随机（种子 20261218），800 训练 / 200 留出；发布前将 200 条并入训练（`--user-data all`），留出指标保留在 `model_metrics_holdout.json`。

合成数据同步放大：`task 7000 / chat 1200 / past 1400 / question 1200 / discuss 800 / hypothesis 800 / negation 1100 / info 5600` → 合成 train 16,784 / val 970 / test 970；再并入七套语料弱标签（428 task 正例 + 399 非任务负例）与真实数据。发布模型 M1 训练样本 21,907、M2 训练样本 19,184。

### 3.2 mini 0.4 架构（`argus-mini-0.4`）

| 模块 | 3.2 的 mini 0.3 | **3.3 的 mini 0.4** |
| --- | --- | --- |
| 字符表示 | 哈希嵌入 2048 行（`fnv1a % 2048`） | **显式字符词表 1,199 字 + 128 UNK 桶**（共 1,327 行），未知字符仍走哈希桶 |
| M1 池化 | 全局 max | **max + mean 拼接**（每个卷积核同时保留最强激活与平均强度） |
| M1 结构 | emb 48 → 3 卷积 k=1/3/5 (144) → max → 176 → 8 | emb 64 → 3 卷积 k=1/3/5 (224) → maxmean → 352 → 8 |
| M2 结构 | emb 36 → 卷积 k=3 d=1/2 (144) → 9 | emb 48 → **3 层卷积 k=3 d=[1,2,4] (176)，末层残差** → 9 |
| 参数 | 391,649 | **969,474**（权重 967,905 + 偏置 1,569） |
| 权重体积 | int8 383 KB / JS 572 KB | **int8 945 KB / JS 1.32 MB** |
| 训练 | 交叉熵 + 类别权重，dropout | 同左，dropout 0.28/0.08、label smoothing 0.03、wd 3e-4，M2 末层残差 |

- 推理仍为纯 JS（`ArgusModel` IIFE），支持 `vocab / unk_rows / maxmean / convs 数组 / residual`，并兼容旧权重结构；权重缺失自动关闭；
- 权重文件不含任何 `XMLHttpRequest / fetch / WebSocket / sendBeacon`；加载与推理均在本机完成；
- 训练脚本支持 `--profile small|ultra`、`--user-data train|all|none`、`--user-repeat`、`--feedback/--no-feedback`，随机种子固定。

### 3.3 指标

**A. 留出训练轮（200 条真实句完全未见，`model_metrics_holdout.json`）**

| 指标 | 结果 |
| --- | --- |
| 合成测试 M1 准确率 / 宏 F1 | 99.79% / 99.76% |
| 合成测试 M2 span F1 / 逐字准确率 | 96.97% / 99.26% |
| 真实留出 200 条 M1 任务准确率 | **100%**（pTask 均值 0.910，≥0.5 命中 99.5%，≥0.85 命中 93.5%） |
| 真实留出 200 条 M2 span F1 | **99.17%**（P 98.9% / R 99.45%），逐字准确率 99.6% |
| 真实留出分槽位 F1 | DATE 99.28% · TIME 100% · PLACE 99.59% · CORE 97.99% |

**B. 发布模型（1000 条并入训练，`model_metrics.json` + `tools/eval_user_dataset.js`）**

| 指标 | 结果 |
| --- | --- |
| 合成测试 M1 准确率 / 宏 F1 | 99.79% / 99.75% |
| 合成测试 M2 span F1 / 逐字准确率 | 96.78% / 99.40% |
| 全量 1000 条 M1 任务准确率 | 100%（pTask 均值 0.913，≥0.85 占 98.8%） |
| 单任务时间原文完整覆盖 | **800 / 800（100%）** |
| 地点原文完整覆盖 | **1000 / 1000（100%）** |
| 核心覆盖 | **1000 / 1000（100%）** |
| 逐字标签一致率 | **98.8%**（DATE 100% · TIME 100% · PLACE 98.8% · CORE 97.0%） |

> 说明：B 组为发布模型在其训练覆盖数据上的拟合表现，用于报告上限；泛化表现以 A 组留出 200 条为准。唯一失败例为 `td-0179` 把“学校自习室”切成“学校自习 / 室自习”，不影响守卫标题与日期。

**C. 野生对照与离线守门（`eval_wild.js` / `eval_assist.js` / `eval_shadow.js`）**

- 野生 27 条任务 **27/27**、37 条非任务 **37/37**；
- `argusAssistFilter` 对野生句放行 25 条（均为任务且标题正确）；七套语料 leftovers 55 条仅放行 1 条 `去洗车 → 洗车`（pTask 0.92），制度/接龙/邮箱等噪声全部被守门挡住；
- 影子回放 2,124 分句：任务判定一致 91.5%，差异计数 日期 101 / 时间 62 / 地点 97 / 标题 67；影子仍只观察不改结果。

### 3.4 反馈闭环（R087）

- **自动收集**（本机 `localStorage: rige_feedback_v1`，最多 300 条，按“文本+标签”去重）：
  - 手动建卡保存（`manual`）、改标题/编辑保存（`edit`）；
  - 补位/待确认卡被勾选加入（`confirm` / `assist`）；
  - 高置信卡被取消勾选（记为 `not_task`，`reject`）。
- **一键导出**：设置/影子面板/我的学习面板均有「导出训练反馈」，下载 `日格训练反馈-YYYYMMDD.jsonl`：
  - `{"kind":"label","text","label":"task|not_task","title","date","time","place","source"}`（`label` 来自反馈库与手动学习 exemplar）；
  - `{"kind":"shadow","text","ruleTask",...,"diff":{...}}`（最近 60 条影子分歧，仅作 hard 分析）。
- **回灌训练**：`python3 tools/feedback_to_training.py <导出的.jsonl>` → 生成 `tools/data/feedback_clauses.jsonl`（正例进 M1+M2，拒绝只进 M1 作 `info` 负例）与 `feedback_shadow.jsonl`（不直接训练）；`train_model.py` 默认 `--feedback` 自动并入下一轮训练。
- 全部只在本机生成、本机保存，不上传任何服务器。

---

## 4. 守卫 Guard 3.2/3.3 变更（保留）

- **3.1**：`完成 + 教研/培训/研修…` 不再缩成“出教研”，得到 **完成网上教研**；描述性“有……环节”、纯时长“时长约10分钟”、客套安排“等你消息…就行”、接龙尾巴、设施位置碎片不成卡也不进未识别。
- **3.2**：月末/第 N 个周几/最后工作日/固定公历节日（元旦等）日期；把字句标题（交材料、准备材料、交回执单）；并列宾语保留（交教案和课件）；顺序动作切分（先开会，再改作业，最后填表 → 三张卡）；“地点改到二楼会议室”并回上一张卡；“明天去不了/如果下雨改期/时间不变”等噪声排除。
- **3.3**：`argusAssistFilter` 补位阈值由 0.85 调至 **0.80**（0.4 模型校准后，恢复“去学滑雪 → 学滑雪”“元旦去泡温泉 → 泡温泉”“记得带伞”等短祈使补位）；修复标题空值判断顺序；规则登记新增 R086（mini 0.4）与 R087（反馈闭环）。

---

## 5. 验证结果（全部为实际运行输出）

| 套件 | 命令 | 结果 |
| --- | --- | --- |
| 解析器 + 学习 + 种子 | `node tests/run_tests.js` | **127 / 127** |
| mini + 补位 + 影子 + 反馈闭环 | `node tests/run_model_tests.js` | **73 / 73** |
| 真实浏览器 E2E | `python3 tests/e2e_browser.py` | **47 / 47** |
| 七套历史语料 | `node tests/run_corpus7.js` | **684 / 685**（唯一失败仍为 CH012 缺原文比赛日期，与基线一致） |
| 真实任务句评估 | `node tools/eval_user_dataset.js` | 1000 条全量指标见 §3.3 B |
| 野生对照 | `node tools/eval_wild.js` | 任务 27/27，非任务 37/37 |
| 补位离线评估 | `node tools/eval_assist.js` | 55 leftovers → 放行 1 条，正确 |
| 反馈转换脚本 | `python3 tools/feedback_to_training.py <导出文件>` | label/shadow 分流，正例生成 M1+M2 槽位训练样本 |

E2E 新增覆盖：手动建卡/改标题写入 `rige_feedback_v1`、面板显示“训练反馈：已收集 N 条”、导出 `日格训练反馈-*.jsonl` 且同时包含 `label` 与 `shadow` 行。

---

## 6. 兼容与注意点

1. **部署三件套**：`index.html`、`sw.js`、`argus-model.js` 一起覆盖；只换 `index.html` 会因模型版本不匹配提示“不支持的模型版本”，守卫解析与学习照常；
2. **Service Worker**：缓存名 `rige-pwa-v3-3-0`，自动清理 `rige-pwa-*` 旧缓存；`argus-model.js` 约 1.32 MB，首次加载后离线可用；
3. **数据格式**：任务字段、`rige_personal_v1`、备份码/备份文件格式均未变；新增 `rige_feedback_v1`（本地反馈，不进备份）；
4. **性能**：模型变大后单句 M1+M2 推理在 Node 约数毫秒，手机浏览器会慢数倍；模型仅用于守卫漏句补位/影子观察，解析主流程不等待模型；可在设置页关闭 mini 补位；
5. **隐私**：1000 条任务句仅保存在本工作区 `tools/data/` 用于训练，不随静态站点发布；App 反馈只在本机生成与导出。

---

## 7. 下一步建议

1. 日常使用中留意“待确认 · mini 补位”卡：对的勾选、错的改标题（自动记反馈）；高置信卡误报时取消勾选（自动记 `not_task`）；
2. 用一段时间后，设置 →「mini · 记录与分歧」→ 导出训练反馈，运行 `python3 tools/feedback_to_training.py <文件>` 后重训即可；
3. 若某类误报集中出现，优先补 `argusAssistFilter` 守门条件（最稳）；积累足够真实反馈后再考虑下一轮参数扩展。

---

*本报告所有数字均来自本仓库内可复跑脚本的实际输出；训练随机种子固定为 20261218。*
