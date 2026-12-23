# 问学 · EduHarness（Wenxue · EduHarness）

**以简体中文为主体、原生适配多语言教学的开源 AI 教育控制论操作系统。**

覆盖 **K12 全年龄段学科教育、科学教育与具身智能（STEM/PBL）、全套教学资料生产（教学设计 / 教案 / PPT / 逐字稿 / 学习单）、教师岗前培训与继续教育（CPD）、成人/高校/职业实训、以及多语言/双语 CLIL 教学**。

```text
目标倒推 (Goal Backward-Design) -> 诊断基线 (Ability Diagnosis) -> 先尝试再教学 (15-30 min)
  -> 来源级六要素反馈 -> 显式纠错修订 -> 独立新情境迁移验证
  -> 服务端隔离专项考核 (禁检索/防自报) -> 真人教研人工签审门禁
```

> **公私边界铁律（必读）**
> 本开源仓库（`edu-harness`）**仅包含**通用教育控制面协议、状态机引擎、6 大领域插件包、14 项可移植 `SKILL.md`、中文主体 Web 工作台与课堂双屏模式、三端适配器、评测/审计工具及人工合成脱敏样例。
> **任何机构的私有课件知识库、第三方培训素材、真实学员问答与录像均严禁进入本开源仓库**——内部培训机构仅将私有课程包发给内部学员，并通过包外隔离路径本地导入。用单文件渲染器生成的本校课件、逐字稿和学员作答同样留在包外，不得提交回本仓库。

---

## 实机界面与正式课堂双屏实拍

| 中文主体总览与六大可插拔领域包 | 正式课堂双屏模式（教师提词 vs 纯净学生投屏） |
|---|---|
| ![总览与六大领域包](docs/assets/screenshots/01_overview_domain_packs.png) | ![正式课堂双屏模式](docs/assets/screenshots/05_classroom_dual_screen.png) |

更多实拍截图（先尝试再教学闭环、全套资料跨稿与 PPT 红线拦截、正式考核服务端锁定 403、中英双语 CLIL 切换）与 Codex 课堂操作指引，见 **[06 · 功能实拍演示与课堂使用指南](docs/06_DEMO_AND_CLASSROOM_GUIDE.md)**。

---

## 完整中文文档体系（是什么 → 为什么 → 蓝图 → 施工图 → 使用说明 → 演示与治理）

- **[00 · 总览与阅读地图 (`docs/00_INDEX.md`)](docs/00_INDEX.md)**
- **[01 · 是什么 & 为什么 + 常青藤 / MIT 100x 工程化标尺 (`docs/01_WHAT_AND_WHY.md`)](docs/01_WHAT_AND_WHY.md)**
- **[02 · 完整系统架构蓝图 (`docs/02_BLUEPRINT.md`)](docs/02_BLUEPRINT.md)**
- **[03 · 工程施工图与协议/数据模型 (`docs/03_CONSTRUCTION_DRAWINGS.md`)](docs/03_CONSTRUCTION_DRAWINGS.md)**
- **[04 · 全角色使用说明：开发者 / 管理员 / 参训学员 (`docs/04_USER_AND_OPERATOR_MANUAL.md`)](docs/04_USER_AND_OPERATOR_MANUAL.md)**
- **[05 · 四层评测金字塔、防作弊红队与开源治理 (`docs/05_EVALUATION_AND_GOVERNANCE.md`)](docs/05_EVALUATION_AND_GOVERNANCE.md)**
- **[06 · 功能实拍演示与课堂 / Codex 使用指南 (`docs/06_DEMO_AND_CLASSROOM_GUIDE.md`)](docs/06_DEMO_AND_CLASSROOM_GUIDE.md)**
- **[07 · 生态对接与不重复造轮子指南：OmniEdu / GenMentor 融合 (`docs/07_ECOSYSTEM_AND_INTEGRATION.md`)](docs/07_ECOSYSTEM_AND_INTEGRATION.md)**

---

## 架构设计：轻量化零信任内核 + 六大可插拔领域包（Domain Packs）

| 领域插件包 (`packs/`) | 覆盖范围 | 核心红线与人工门禁 |
|---|---|---|
| [`teacher-training`](packs/teacher-training/pack.json) | 教师岗前培训 + 继续教育（CPD 视频切片教练、异步反思） | 教师隐私盾、禁止仅交 AI 总结、AI 永不自动发证 |
| [`courseware-authoring`](packs/courseware-authoring/pack.json) | 课程总纲 / 教学设计 / 表格式教案 / PPT 与备注 / 完整逐字稿 / 学习单 / 手册 | 五大红线保护、跨稿逐页同步、外发清洗去内部语 |
| [`k12-subjects`](packs/k12-subjects/pack.json) | K12 小学 / 初中 / 高中全年龄段学科教育 | 苏格拉底启发不直接吐答案、写作留痕、未成年人数据隔离 |
| [`science-pbl`](packs/science-pbl/pack.json) | 科学教育、STEM 实验、具身智能与 MIT HTMAA 项目制 | 实证证据优先、破除“会动=智能”、硬件安全与离线诚信 |
| [`adult-vocational`](packs/adult-vocational/pack.json) | 高校本硕、职场技能升级、企业内训与岗位认证 | 岗位交付倒推、已掌握跳过、明确内部认证非国家资格 |
| [`multilingual`](packs/multilingual/pack.json) | 中文为主体 + 外语 Roleplay / 错因解析 / 双语 CLIL 教学 | 预留任意 BCP-47 语种、跨语种检索保留源页码 |

---

## 一条命令多端安装 & 5 分钟零依赖上手（Python 3.9+）

```bash
cd education_harness

# 0. 一条命令安装至全部三端（Codex / WorkBuddy / 豆包零阻塞降级包，共 17 项可移植技能）
bash install.sh --target all

# 1. 一键启动中文主体极简 Web 工作台与课堂双屏授课视图
PYTHONPATH=src python3 -m education_harness.web --host 127.0.0.1 --port 8788
# 浏览器访问 http://127.0.0.1:8788

# 2. 或使用 CLI 跑通公开脱敏样例（数据库存放在包外路径）
DB_PATH="/tmp/edu-harness-demo/demo.sqlite"
python3 -m education_harness --db "$DB_PATH" seed-sample examples/sanitized_sample_curriculum.json
python3 -m education_harness --db "$DB_PATH" provision demo_t01 "样例学员" "第1组" "L01"
python3 -m education_harness --db "$DB_PATH" call demo_t01 get_next_task req-task-1

# 3. 运行全量自动化测试、8 项离线质量门槛评测、6 轮 AI 提问对话审计与公私边界扫描
python3 -m unittest discover -s tests -v
python3 -m education_harness.cli eval-report
python3 -m education_harness.cli audit-dialogue /path/to/raw_dialogue.md --min-turns 6
python3 -m education_harness.cli audit-public

# 4. 把合成样例渲染成单文件互动课件（连线 / 分类 / 排序 / 填空，双击即可打开）
# 默认学生投屏不显示教师按钮；教师模式用同一文件加 ?teacher=1
python3 -m education_harness.cli render-interactive examples/interactive_paper_boat.json -o /tmp/paper-boat.html

# 5. v0.6：班级成绩工作台、活页质检、寒假古诗文交付包（输出都放在包外路径）
python3 -m education_harness.cli render-class-workbench examples/workbench_grade8_final.json -o /tmp/workbench.html
python3 -m education_harness.cli render-interactive examples/live_linear_function.json -o /tmp/live-math.html
python3 -m education_harness.cli qa-courseware /tmp/live-math.html --spec examples/live_linear_function.json --skip-browser
python3 -m education_harness.cli build-delivery-pack examples/delivery_poem_winter.json -o /tmp/delivery-pack/ --tts manifest
```

### 内部私有课程本地导入（仅管理员在包外路径操作，严禁入库公开）

支持单课 7 类 PDF 或多单元 16 课批量 Manifest 导入（带 SHA-256 与路径穿越防护，详见 [施工图](docs/03_CONSTRUCTION_DRAWINGS.md)）：
```bash
PYTHONPATH=src python3 -m education_harness \
  --db "$HOME/.local/share/edu-harness-private/cohort.sqlite" \
  import-pilot /path/to/private/manifest.json /path/to/private/course_root
```

---

## 三端跨平台适配（Codex / WorkBuddy / 豆包工作）

- **OpenAI Codex（Tier 1 原生）**：[`adapters/codex/README.md`](adapters/codex/README.md)（`.agents/skills/` + `AGENTS.md` + Actor 绑定 MCP stdio）
- **腾讯 WorkBuddy（Tier 2 轻量适配）**：[`adapters/workbuddy/README.md`](adapters/workbuddy/README.md)（`install_workbuddy.sh` + `CODEBUDDY.md` + MCP 模板，改规则后新建会话）
- **豆包工作 / 个人版（Tier 3 零阻塞降级）**：[`adapters/doubao/DOUBAO_FALLBACK_PROMPT_PACK.md`](adapters/doubao/DOUBAO_FALLBACK_PROMPT_PACK.md)（附件 3 件套 + 可复制追问提示词）

## 版本纪要

包版本 **0.6.0**（`src/education_harness/__init__.py` 与 `pyproject.toml`）。控制面协议仍是 **1.0.0**，掌握度状态机、考核锁和人工签审没有改语义。v0.2–v0.4 的能力此前写在提交说明里，包版本字符串当时仍是 0.1.0；v0.5 起与里程碑对齐。

| 里程碑 | 补了什么 |
|---|---|
| v0.2 | 中文主体的多语言控制面、六大领域包、Web 工作台与课堂双屏 |
| v0.3 | OmniEdu 多模态桥接、GenMentor 式先修技能图路由、`eval-report` |
| v0.4 | 6 轮 AI 提问标准、提示公式、`audit-dialogue` |
| v0.5 | 单文件 HTML 互动课件（连线、拖拽分类、排序、填空）、同步教案/逐字稿、分步讲解、错因下一练、原创绘本式语言启蒙页。样例：[examples/interactive_paper_boat.html](examples/interactive_paper_boat.html) |
| v0.6 | 学生投屏默认隐藏教师入口；离线班级成绩工作台；活页预测—实验—结论与 `qa-courseware` 双轨质检；寒假古诗文多模态交付包。样例见 `examples/workbench_grade8_final.json`、`examples/live_linear_function.json`、`examples/delivery_poem_winter.json` |

## 开源许可与贡献

- 开源协议：**Apache-2.0**（见 [LICENSE](LICENSE) 与第三方归属声明 [NOTICE](NOTICE)，包含 Matt Pocock `grill-me` MIT 许可致谢）。
- 贡献与安全边界：见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [SECURITY.md](SECURITY.md)。
