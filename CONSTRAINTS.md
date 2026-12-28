# 日格（rige）项目约束与启动说明

> 新会话开始前先读本文件，再读 `REPORT.md` 的最新章节。本文件只记录**不能违背的约束**、**当前状态**和**固定流程**，不重复历史细节。

## 0. 可直接复制的启动提示

```
请先读 /workspace/rige-argus-2.1/CONSTRAINTS.md 与 REPORT.md 最新章节，再动手。
本次任务：<在这里写>
```

## 1. 当前状态（2026-12-28）

| 项 | 值 |
| --- | --- |
| 工作区 | `/workspace/rige-argus-2.1/` |
| 发布仓库 | `/tmp/rige-repo`（`bolaven1111/rige`，`main`） |
| 线上地址 | https://bolaven1111.github.io/rige/ |
| 应用版本 | `APP_VERSION = "V4.1.2"` |
| 模型号 | `ARGUS_VERSION = "4.1.0"`，`ARGUS_MODEL_VERSION = "argus-mini-1770k"` |
| mini 规模 | 1770K，1,773,858 参数，int8 约 1.77 MB，`argus-model.js` 2,436,484 字节 |
| SW 缓存 | `rige-pwa-v4-1-2`（`sw.js`） |

## 2. 硬约束（不可违背）

1. **纯本地、零联网**：不上传用户文本，不调用外部 API；运行时无第三方依赖，全部原生 JS/HTML/CSS，ES5 风格。
2. **数据兼容**：既有任务字段、本地存储、备份格式保持向后兼容，不做破坏性迁移。
3. **大爆炸底线：逐字保留**。切分只改切口、绝不删字改字；任何输入必须满足 `segment(t).join("") === t`。虚词、日期、时间、数字、标点、空格都要保留（可选不可删）。函数末尾保留兜底校验，不一致时退化为逐字词块。**V4.1.1 曾因过滤虚词/日期被用户严厉否决，不得重犯。**
4. **只改进能力，不擅自扩大改动范围**：用户说改哪里就改哪里，不顺手删功能、不替用户做取舍；拿不准先问或先只回答不改文件（用户说「仅回答」时绝不改文件）。
5. **原创优先**：不复制来源不明或许可证不兼容的开源代码/语料；教师 1000 条数据集是用户提供，预处理与派生负例均为自研（`tools/prep_teacher_data.py`）。
6. **模型不抢主导**：守卫 Guard 高置信结果 mini 不可推翻；mini 只做否决/补漏，且只能降级为「待确认」，不直接删卡。
7. **测试必须过**：每次改动跑完整回归，不达标不交付、不推送。
8. **语料 CH012 已按要求删除**，不要再加回（`tests/corpus7/suite5.json`、`tools/data/corpus_clauses.jsonl`、`tools/eval_shadow.js` 均已同步，语料 684 条）。

## 3. 版本号规则

- **应用版本** `APP_VERSION`：界面、解析、切分、交互等非权重改动只升它（如 V4.1.2）。
- **模型号** `ARGUS_VERSION`：即 Argus 的版本号，**包含守卫 Guard 与 mini**，任一部分权重变动就升它（如 4.1.0 → 4.2.0）。
- **mini 命名**：不用 0.x，按参数量以 10K 粒度命名，`miniLabel(params) = "mini " + Math.round(params/10000)*10 + "K"`；内部标识 `argus-mini-<xxx>k`，脚本地址 `./argus-model.js?v=<xxx>k`，正则 `/^argus-mini-\d+k$/i`。
- **每次发布**都要同步改：`sw.js` 的 `CACHE_NAME`（`rige-pwa-v<app用连字符>`）、`index.html` 的 `logs` 更新日志、`sheetArgus()` 模型档案（若模型号变）、测试里的版本断言、`REPORT.md`、对应版本补丁 `argus-<版本>.diff`（相对 V3.6.3 基线 `/tmp/rige-base/`）。
- 设置页分开显示：应用版本、模型号（Argus 4.x.x）、mini 参数量。

## 4. 文件地图

| 文件 | 作用 |
| --- | --- |
| `index.html` | 单文件应用：UI、解析器（V4 候选—裁决）、`segment()` 大爆炸切分、版本常量与更新日志 |
| `sw.js` | Service Worker，预缓存清单与 `CACHE_NAME` |
| `argus-model.js` | 量化后的离线模型（M1 判定 + M2 逐字标注），由 `tools/export_model.py` 生成 |
| `tools/train_model.py` | 训练脚本（profile `ultra6`；`--teacher-data train|all|none`、`--teacher-repeat`） |
| `tools/prep_teacher_data.py` | 教师 1000 条 → 训练/留出/子句/负例 |
| `tools/prep_user_data.py` | 用户数据预处理 |
| `tools/export_model.py` | 导出 `argus-model.js` 与 `tools/model_raw.npz`、指标/fixtures |
| `tools/data/` | 语料与派生数据（`teacher_1000.jsonl`、`v4_train/eval.jsonl`、`corpus_clauses.jsonl` 等） |
| `tests/run_tests.js` | 静态与解析回归（157 条） |
| `tests/run_model_tests.js` | 模型结构与行为回归（73 条，参数 150–220 万、版本 1770k） |
| `tests/run_v4_tests.js` | V4 解析回归（118 条） |
| `tests/run_chunks_tests.js` | 大爆炸切分专项（31 条，含逐字还原 100% 与质量门槛） |
| `tests/run_corpus7.js` | 语料回归（684 条） |
| `tests/e2e_browser.py` | Playwright 端到端（107 条，含版本展示、切分、键盘/侧滑等） |
| `REPORT.md` | 交付报告，每次改动在「1.0.x」章节追加 |

## 5. 改动与验证流程

1. 先读 `CONSTRAINTS.md`、`REPORT.md` 最新章节和相关代码，确认改动边界；「仅回答」时只回答，不动文件。
2. 改 `index.html` 后先抽脚本做 `node --check`（脚本在第二个 `<script>` 块）。
3. 完整回归（全部在 `/workspace/rige-argus-2.1` 下执行）：

```bash
node tests/run_tests.js
node tests/run_model_tests.js
node tests/run_v4_tests.js
node tests/run_chunks_tests.js
node tests/run_corpus7.js
python3 tests/e2e_browser.py
```

4. 涉及模型权重：先备份旧 `argus-model.js` / 指标，跑 `tools/train_model.py` 与 `tools/export_model.py`，把留出集指标写入 `REPORT.md`，再更新 `ARGUS_VERSION`、`ARGUS_MODEL_VERSION`、`?v=<xxx>k`、`sw.js` 预缓存与测试断言。训练耗时约 4–5 分钟，可后台跑。
5. 更新版本号、`logs` 更新日志、测试断言、`REPORT.md`，生成补丁：`diff -u /tmp/rige-base/index.html index.html > argus-<版本>.diff`。
6. 同步到 `/tmp/rige-repo`（`index.html`、`sw.js`、`REPORT.md`、`argus-model.js`、`tools/`、`tests/`、补丁），commit 并推送。

## 6. 发布

- 推送用**临时** `GIT_ASKPASS` 脚本（用户名 `bolaven1111`，密码为 GitHub 令牌），推送后**立即删除**脚本；**不要把令牌写进任何仓库文件或文档**。若用户提供新 PAT，用新的。
- 推送后 3 秒左右核对远端：`raw.githubusercontent.com/bolaven1111/rige/main/index.html` 的 `APP_VERSION` 与 `sw.js` 的 `CACHE_NAME`，并确认 `argus-model.js` 字节数。
- 交付时提醒用户：手机端如下拉未更新可刷新/重开；**历史会话里暴露过的 GitHub token 应尽快吊销并换新**。

## 7. 已踩过的坑（不要重犯）

- 大爆炸 V4.1.1 擅自剔除虚词/日期 → 用户强烈不满，V4.1.2 改回逐字保留。**切分只谈切口，不谈删减。**
- iOS 键盘：底部弹层必须用 `visualViewport` 真实矩形定位（`--vvh` / `--vvt`），不能用 `scrollTo(0,0)`，否则挡住粘贴框。
- 侧滑返回白边：`#edge-underlay.edge-home` 要铺满安全区并用纸色/同色底；commit 时先 `goBack()` 再移除 underlay。
- 编辑页抓手：热区 ±48px，`.shead` 空白处也可拖；高度用 `min(95dvh, calc(100dvh - var(--kb) - safe-top - 12px))`。
- `extractAssignee` 的 `ASSIGNEE_STOP` 必须排除「具体/相关/有关/及时/提前」等非人名，否则误判责任人。
- `parseMulti` 的 `raw` 要经 `cleanSegment(raw)` 再去匹配。
- 多处 Python 补丁因锚点文本不完全一致失败 → 改前先 `grep` 确认原文；大批量替换后必须 `node --check` 并跑测试。
- `miniLabel` 只能定义一次（放在 `argusShadowSummaryText` 前）。
- 模型改动后务必区分「留出集指标」（泛化）与「全量训练后 eval」（不作泛化口径），报告里不要混写。

## 8. 待办 / 可选项

- **mini 分词头**（用户已认可的方向，属最后一步）：若规则+mini 现成跨度仍不够，给 mini 共享字符编码器加一个小分词头（BIO 或 动作/对象/人物/地点/时间 标签），需先标 200–300 条金标标题；高风险，先评估再动，版本号按 Argus 升级处理。
- 交互补救可考虑：词条点击合并/长按拆开、本地记忆用户偏好（不联网）。
- `/root/uploads` 下的原始 `todo_dataset_teacher_1000.csv` 未纳入发布仓库（只纳入 jsonl 与派生文件），如需可另行归档。
