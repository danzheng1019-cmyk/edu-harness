# 04 · 全角色使用说明（User, Operator & Trainee Manual）

> 本手册覆盖三类真实角色：**① 首次体验者/开发者（5 分钟跑通）**、**② 培训教务与教研管理员（Operator：私有课程包分发、导入与人工签审）**、**③ 参训教师/学员（Trainee：三端安装、每日闭环与零阻塞降级）**。

---

## 一、5 分钟零依赖跑通指南（公开脱敏样例）

适用环境：macOS / Linux / Windows，Python 3.9+（核心流程无需安装任何第三方依赖）。

```bash
cd education_harness
export PYTHONPATH=src

# 1. 创建包外临时数据库并导入公开合成样例（切勿把私有库放在 education_harness 目录内）
DB_PATH="/tmp/edu-harness-demo/demo.sqlite"
python3 -m education_harness --db "$DB_PATH" seed-sample examples/sanitized_sample_curriculum.json

# 2. 管理员为样例学员建档并绑定认领课时 L01
python3 -m education_harness --db "$DB_PATH" provision demo_t01 "样例学员" "Group1" "L01"

# 3. 学员通过服务端 Actor 绑定接口获取学习目标与首个 15–30 分钟先尝试任务
python3 -m education_harness --db "$DB_PATH" call demo_t01 get_learning_goal req-goal-1
python3 -m education_harness --db "$DB_PATH" call demo_t01 get_next_task req-task-1

# 4. 运行全套自动化测试、离线评测与公私边界扫描
python3 -m unittest discover -s tests -v
python3 -m education_harness.cli eval
python3 -m education_harness.cli audit-public

# 5. 渲染公开合成样例为单文件互动课件（输出可改到任意路径；本校课件不要写回仓库）
python3 -m education_harness.cli render-interactive examples/interactive_paper_boat.json -o /tmp/paper-boat.html
python3 -m education_harness.cli render-class-workbench examples/workbench_grade8_final.json -o /tmp/workbench.html
python3 -m education_harness.cli qa-courseware /tmp/paper-boat.html --spec examples/interactive_paper_boat.json --skip-browser
python3 -m education_harness.cli build-delivery-pack examples/delivery_poem_winter.json -o /tmp/delivery-pack/
```

如需启用官方 MCP `stdio` 传输（供 Codex / WorkBuddy 连接），在独立虚拟环境中安装可选依赖：
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[mcp]"
python3 -m education_harness --db "$DB_PATH" mcp demo_t01
```

---

## 二、培训教务 / 教研管理员操作手册（Operator SOP）

> **核心原则**：私有课件知识库**绝不开源、绝不提交至本仓库**，仅通过内部渠道发放给本期参训学员；管理员在受信任工作站执行导入、建档与人工签审。

### 步骤 1：准备并分发内部私有课程包
1. 确认内部课程最新版本（核对版本号、7 类原件完整度与文件哈希，移除旧版审阅稿）。
2. 将私有课程包仅通过内部受控渠道发给本期参训学员，并明确标注“仅限内部培训使用，外传/商用须另行授权”。

### 步骤 2：将私有课程导入包外本地数据库（`import-pilot`）
1. 在开源仓外部创建私有数据目录（例如 `$HOME/.local/share/edu-harness-private/`）。
2. 按 [03_CONSTRUCTION_DRAWINGS.md](03_CONSTRUCTION_DRAWINGS.md) 第四节编写包含 7 类 PDF（`slides`、`instructional_design`、`lesson_plan`、`transcript`、`worksheet`、`operations_manual`、`unit_guide`）的 `manifest.json`。
3. 执行导入（需已安装 `pymupdf` / `fitz`）：
   ```bash
   PYTHONPATH=src python3 -m education_harness \
     --db "$HOME/.local/share/edu-harness-private/cohort.sqlite" \
     import-pilot /path/to/private/manifest.json /path/to/private/course_root
   ```
4. 核查输出 JSON 中的每份文件 `sha256`、`indexed_pages` 与 `"approved_for_training": false` 提示，完成教研抽检后再用于正式教学。

### 步骤 3：为每位参训学员建档并分配独立 Actor
```bash
PYTHONPATH=src python3 -m education_harness \
  --db "$HOME/.local/share/edu-harness-private/cohort.sqlite" \
  provision trainee_01 "张同学" "第1组" "L01"
```
- 每位学员只能通过分配给自己的 `actor` 访问自己的学习记录与认领课时，无法越权查看或修改他人数据。

### 步骤 4：教研人工审核与证书准入签审（不可由 AI 替代）
当学员完成 Agent 陪学、组内磨课、公开评课、Agent 专项考核并提交完整归档后，由具名教研员逐项录入人工审核结论：
```bash
# 1. 设备安全实操人工审核
PYTHONPATH=src python3 -m education_harness --db "$DB" human-review trainee_01 L01 "王教研员" device_safety approved "现场安全距离、电源检查与离线应急话术达标"

# 2. 完整标准课时录像人工审核
PYTHONPATH=src python3 -m education_harness --db "$DB" human-review trainee_01 L01 "李教研员" full_lesson_video approved "40分钟完整录像科学准确、互动有效"

# 3. 最终内部授课准入签审
PYTHONPATH=src python3 -m education_harness --db "$DB" human-review trainee_01 L01 "教研负责人" qualification_signoff approved "准予该课时内部试教"
```
- **安全护栏**：如果输入 `reviewer` 为 `agent`/`ai`/`bot`/`system`，系统会立即报错拒绝；如果三项中有任一项后续被改为 `rejected` 或 `needs_revision`，`get_certificate` 自动收回准入资格。

---

## 三、参训学员实战手册（Trainee Playbook）

### 3.1 选择你的客户端平台（三端决策树）

```mermaid
flowchart TD
    Q1{"你的电脑是否已装好 OpenAI Codex？"}
    Q1 -- 是 --> P1["首选 Codex (Tier 1): 复制 skills/ 到 .agents/skills/ + 配置 MCP"]
    Q1 -- 否 --> Q2{"是否已装腾讯 WorkBuddy？"}
    Q2 -- 是 --> P2["优选 WorkBuddy (Tier 2): 运行 install_workbuddy.sh -> 务必新建会话"]
    Q2 -- 否 --> P3["使用豆包工作/个人版 (Tier 3): 附件上传本课3件套 + 复制 DOUBAO_FALLBACK_PROMPT_PACK.md"]
```

- **Codex 安装指引**：见 [../adapters/codex/README.md](../adapters/codex/README.md)
- **WorkBuddy 安装指引**：见 [../adapters/workbuddy/README.md](../adapters/workbuddy/README.md)（提醒：**安装或改规则后必须新建对话窗口 New Session**）
- **豆包零阻塞降级包**：见 [../adapters/doubao/DOUBAO_FALLBACK_PROMPT_PACK.md](../adapters/doubao/DOUBAO_FALLBACK_PROMPT_PACK.md)

### 3.2 学员每日标准学习闭环与 AI 提问能力训练（至少 6 轮有效闭环对话）

> **核心理念**：公开作业与教研审核**看的是「你会不会向 AI 提问、设边界、追证据与自主纠错」**，而不是看 AI 回答得多漂亮。严禁删掉自己的提问只留 AI 答案，严禁只交 AI 生成的总结。

**高质量提问 4 步公式**：`① 情境与课次` + `② 个人初稿/先作答` + `③ 边界与红线约束` + `④ 追问与迁移验证`

**单课至少 6 轮有效往返对话闭环**（每轮均须保留「学员原始提示词 + Agent 原始回复」）：
1. **第 1 轮 · 定边界**：说明认领课次、学段、目标与红线约束（如“不要直接给答案，一次只问一题，严格按最新原件页码核对”）。
2. **第 2 轮 · 先独立作答**：先写出自己的理解、讲法或课件修改方案，再请 Agent 诊断缺口（禁止空手伸手要成品）。
3. **第 3 轮 · 追证据与反质疑**：追问反馈的原文文件名与页码，或反问概念边界（如“学生反问遥控车也会动怎么区分？”）。
4. **第 4 轮 · 自主纠偏复核**：根据暴露的缺口自己改写表述或教学环节，再请 Agent 逐条复查五大红线。
5. **第 5 轮 · 突发场景压测**：主动设定小学课堂真实难题（学生打断质疑、设备断网无响应等），演练安全与应急话术。
6. **第 6 轮 · 新情境迁移 + 提问复盘**：换一个新课堂情境独立验证，文末用 3 句话写**《提问复盘》**（哪一轮问得最准、哪一轮太宽泛、下次怎么改问法）。

- **防注水红线**：「帮我直接写一版完整教案/逐字稿」「继续」「再详细点」「好的谢谢」等伸手要成品或无信息增量的水轮，**一律不计入有效轮次**。
- **自动预审命令**（导出原始对话 Markdown 后可一键自检提问质量与有效轮次）：
  ```bash
  PYTHONPATH=src python3 -m education_harness.cli audit-dialogue /path/to/02_Agent原始对话汇总.md --min-turns 6
  ```
- **同伴三项评课与脱敏归档**：
  - 任何示范课与同伴试讲评课，必须写齐三项：① 值得学习的地方；② 欠缺的点；③ 如果是我讲，我会怎么改；
  - 个人目录命名：`第X组_姓名_第XX课`；Agent 原始对话同时导出 Markdown 与一致 PDF；提交前删除所有 API Key、账号密码、无关私聊与未授权出镜人员信息。

---

## 四、常见故障与应急排错表

| 现象 | 原因 | 立即修复动作 |
|---|---|---|
| `Store private course data outside the Harness package.` | `--db` 路径指向了 `education_harness/` 内部 | 将 `--db` 改到包外目录（如 `$HOME/.local/share/edu-harness-private/pilot.sqlite`） |
| WorkBuddy 导入 Skill 后搜不到或规则未生效 | WorkBuddy 不对当前对话热重载规则/技能 | **新建一个对话窗口（New Session）** 即可加载 |
| WorkBuddy 上传 ZIP 提示安全扫描拦截 | 压缩包内包含未审核脚本 | 只打包 `education_harness/skills/` 下的纯 Markdown 文件夹（零脚本依赖） |
| 豆包个人版找不到“导入 Skill”或 MCP 入口 | 企业版功能受管理员权限/版本号限制 | 直接使用 [DOUBAO_FALLBACK_PROMPT_PACK.md](../adapters/doubao/DOUBAO_FALLBACK_PROMPT_PACK.md) + 上传本课 3 份文件，零阻塞完成全部研修任务 |
| 考核期间调用检索工具报错 `HarnessSecurityError` | 正常安全防护：正式考核模式已锁定一切学习与查库工具 | 完成作答并调用 `submit_assessment` 结束考核后，系统自动解除锁定 |
| `Transfer requires a revision and a distinct response...` | 试图跳步或复制粘贴前轮答案冒充迁移验证 | 先完成 Round 2 纠错修订，再针对新情境写出独立迁移作答 |
