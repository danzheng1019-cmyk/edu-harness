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

### 3.2 学员每日标准学习闭环（严禁只交 AI 总结）
1. **先读后试（Attempt First）**：不要一上来就让 AI 帮你写讲稿或总结整节课。启动 `edu-grill-me`（或粘贴降级提示词），让 AI 围绕你认领的课时**一次只问一个问题**。
2. **独立首答（Round 1）**：凭自己的理解写出真实回答，暴露真实盲区。
3. **核对原文与纠错（Round 2）**：依据 AI 反馈中给出的 `文件名 + 页码`，回到教研组发给你的最新版内部课程资料中核对原文，明确写出“我之前错在哪里”，再提交二次作答。
4. **新情境迁移验证（Round 3）**：在无真机/换班情/学生突发质疑的新情境下完成一次迁移作答，确认真正内化而非死记硬背。
5. **PPT 红线审查**：个性化修改课件前，用 `edu-ppt-workshop` 检查是否误改科学事实、教学目标、核心实验、评价标准或安全规范。
6. **同伴三项评课**：任何示范课与同伴试讲评课，必须写齐三项：① 值得学习的地方；② 欠缺的点；③ 如果是我讲，我会怎么改。
7. **脱敏归档提交**：
   - 个人目录命名：`第X组_姓名_第XX课`；
   - Agent 问答必须提交**完整原始对话（首答 + 追问反馈 + 纠错 + 二次作答 + 迁移验证）的 Markdown 与一致 PDF**；
   - 提交前自查：删除所有 API Key、账号密码、无关私聊与未授权出镜人员信息。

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
