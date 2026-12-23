# 03 · 工程施工图（Construction Drawings & Technical Specification）

> 本文档是可直接对照编码、审查与集成的**工程施工图**：涵盖代码模块拓扑、三库 SQLite ER 模型、Actor 绑定 MCP/CLI 线级契约、7 类原件 Manifest 导入规范、三端适配实现与三阶段演进施工表。

---

## 一、代码模块拓扑与职责表

```text
education_harness/src/education_harness/
├── __init__.py       # 包版本 (__version__=0.6.0) 与协议版本 (__protocol_version__=1.0.0)
├── models.py         # 强类型领域模型: SessionMode, MasteryState, GapCategory, ReviewDecision, Citation, FeedbackCard, LearningTask
├── db.py             # SQLite + FTS5 三库建表、外键约束、审计日志 (HarnessDB)
├── ingest.py         # 公开合成 JSON 导入器 (原子事务回滚) 与私有课程结构化解析基础能力
├── pilot.py          # 7 类课程原件 PDF Manifest 导入器 (PyMuPDF/fitz 逐页提取 + SHA-256 + 路径穿越防护)
├── engine.py         # 核心教育控制论引擎 (EducationHarnessEngine): 路由/3轮状态机/PPT红线/考核判分/20-30-50评课/人工门禁
├── api.py            # 服务端 Actor 绑定安全外观 (TraineeAPI): 15 工具白名单、RESERVED 拦截、考核态锁死、幂等校验
├── mcp_server.py     # 官方 MCP Python SDK (FastMCP) stdio 传输适配层 (Python 3.9+ 兼容)
├── __main__.py       # 受信任管理员与学员统一入口 (seed-sample / import-pilot / provision / human-review / call / mcp)
├── cli.py            # 快捷 CLI 入口 (ingest-sample / curriculum / search / next-task / eval / eval-report / audit-public / audit-dialogue / render-interactive / render-class-workbench / qa-courseware / build-delivery-pack / mcp-serve)
├── interactive.py    # 单文件互动课件渲染器：连线/分类/排序/填空 + 活页；默认隐藏教师入口；不写掌握度状态机
├── workbench.py      # 离线班级成绩工作台：录入、进退步、评语草稿、16:9 大屏
├── courseware_qa.py  # 课件机器质检：静态结构、教师入口、可选浏览器检查
├── delivery.py       # 离线多模态交付包：互动页、手册、音频清单、打印过关卷
├── evals.py          # 可复现离线质量门槛评测运行器 (对齐 PRD QG-1～QG-9)
└── audit.py          # 公私边界、密钥安全与 Markdown 相对断链自动扫描器

配套开源治理与 CI 文件：
- `docs/ci/github-actions-check.yml`（工作流模板；授予 workflow 权限前不要放回 `.github/workflows/`，也不要为了启用 CI 改仓库权限）
- `mcp-dependencies.observed.json`（实测 MCP 传递依赖 SBOM 快照）
- `CONTRIBUTING.md` / `SECURITY.md` / `LICENSE` / `NOTICE`
```

---

## 二、三库 SQLite 数据模型（ER 施工图）

```mermaid
erDiagram
    curricula ||--o{ units : contains
    units ||--o{ lessons : contains
    lessons ||--o{ knowledge_chunks : indexed_by
    lessons ||--o{ demo_segments : has
    lessons ||--o{ assessment_items : tested_by

    teachers ||--o{ learning_goals : owns
    teachers ||--o{ attempts : submits
    attempts ||--o{ feedback_records : receives
    teachers ||--o{ ppt_reviews : requests
    teachers ||--o{ artifacts : uploads
    teachers ||--o{ peer_reviews : evaluated_in

    teachers ||--o{ mastery_states : tracks
    teachers ||--o{ assessment_sessions : takes
    teachers ||--o{ human_reviews : audited_by
    teachers ||--o{ certificates : eligible_for

    curricula {
        text curriculum_id PK
        text title
        text version
        text license
        int is_private
        text source_root
        text ingested_at
    }
    knowledge_chunks {
        text chunk_id PK
        text curriculum_id
        text lesson_id
        text version
        text source_file
        int page_no
        text timestamp_range
        text heading
        text content
    }
    attempts {
        text attempt_id PK
        text teacher_id FK
        text lesson_id
        text task_id
        text mode
        int attempt_round
        text raw_response
        text correction_notes
        int is_transfer_check
        text created_at
    }
    mastery_states {
        text teacher_id PK
        text lesson_id PK
        text dimension PK
        text state
        text evidence_ids_json
        text updated_at
    }
    assessment_sessions {
        text session_id PK
        text teacher_id
        text lesson_id
        text status
        text item_ids_json
        real server_score
        int hard_gates_passed
    }
    human_reviews {
        text human_review_id PK
        text teacher_id
        text lesson_id
        text reviewer_name
        text review_scope
        text decision
        text comments
    }
```

### 检索层扩展施工规范
- **当前基线（零外部依赖）**：`knowledge_chunks_fts`（SQLite FTS5 `unicode61`）+ CJK 子串回退，确保无外网、无编译工具链的学员笔记本上 100% 可检索并精确返回 `source_file / version / page_no`。
- **Phase 2 混合检索升级**：在不改动 `engine.search_knowledge` 返回结构的前提下，于 `db.py` 后挂载 `asg017/sqlite-vec`（`MIT OR Apache-2.0`，锁定 `0.1.x` 次版本）构建 `FTS5 + vec0 + RRF` 混合检索，并用 `docling-project/docling`（`MIT`）替代纯文本提取以支持复杂版面/公式/表格的 `bbox` 与 `charspan` 级溯源。

---

## 三、Actor 绑定协议与 MCP 工具线级契约

### 3.1 服务端强制保留字段（调用方绝对禁止传入）
`TraineeAPI.call(tool, arguments, request_id)` 硬性拦截以下 `RESERVED` 字段，一旦出现在 `arguments` 中直接抛出 `HarnessSecurityError`：
- `teacher_id`（身份由启动时的 `actor` 或 OAuth JWT 绑定，防止越权查改他人记录）
- `lesson_id`（绑定该学员已认领课时）
- `mode`（防止客户端伪造从 `assessment` 切回 `learning`）
- `reviewer_name`（防止学员自审）
- `client_reported_score`（防止自报高分）
- `request_id`（须作为顶层幂等参数显式传递，长度 1–128 字符）

### 3.2 15 项候选工具暴露与隔离矩阵

| 工具名 | 经 `TraineeAPI` / MCP 暴露 | 考核态（`in_progress`）可用性 | 核心服务端守卫规则 |
|---|---|---|---|
| `get_curriculum` | 是 | **阻断** | 返回已索引课程、版本号与 `is_private` 标记 |
| `get_lesson` | 是 | **阻断** | 强制绑定学员认领课时，缺课返回缺失声明 |
| `search_knowledge` | 是 | **阻断** | 返回 `source_file/version/page_no/excerpt`；无命中返回诚实缺件声明 |
| `get_demo` | 是 | **阻断** | 返回示范课时间戳片段；未录制时明确提示缺件，严禁编造 |
| `get_teacher_profile` | 是 | **阻断** | 仅允许读取当前绑定 `actor` 自己的五维掌握图谱 |
| `get_learning_goal` | 是 | **阻断** | 生成/读取四层倒推目标链 |
| `get_next_task` | 是 | **阻断** | 自动跳过 `mastered`/`transfer_verified`，优先分派 `needs_reinforcement` |
| `submit_attempt` | 是 | **阻断** | 强制 `>=20` 字实质作答；Round 1→2 须显式纠错；Round 3 须独立新情境迁移；`request_id` 幂等防篡改 |
| `record_feedback` | **Pilot 阶段对学员关闭** | **阻断** | 防止学员伪造外部反馈；仅接受引擎随 `submit_attempt` 生成的真实反馈 |
| `review_ppt` | 是 | **阻断** | 放行 `expression/example/interaction/visual_layout/transition`，零容忍拦截五大红线改动 |
| `start_assessment` | 是 | **阻断**（不可重开） | 私有库未配经审定题库前默认拒考；返回题干绝不含 `required_concepts` 或答案 |
| `submit_assessment` | 是 | **唯一放行** | 必须提交非空作答；服务端逐题按必含概念与禁用误区判分，锁死会话防二次提交 |
| `submit_artifact` | 是 | **阻断** | 强制 `privacy_scrubbed=true`；`agent_qa_record` 强制 `contains_raw_qa=true`；仅收 `internal_training_only` |
| `get_review_status` | 是 | **阻断** | 汇总考核成绩、归档件、人工审核及 20/30/50 评课计算（自动排自评、>15 分异常告警） |
| `get_certificate` | 是 | **阻断** | 须同时满足“考核硬门禁通过 + 3 项真人教研签审 `approved`”；若任一人工审核被驳回立即失效 |

---

## 四、私有课程 7 类原件本地导入施工规范（`pilot.py`）

为保证内部培训课程知识库**永不混入开源包、永不缺失关键页码、永不发生版本混用**，`import-pilot` 强制执行以下 5 道闸门：

1. **物理路径闸门**：目标 `--db` 数据库路径**严禁位于 `education_harness/` 目录内**（`__main__.py` 代码硬拦截）。
2. **七件套完备闸门**：Manifest 的 `sources` 必须精确包含 7 类互不重复的 PDF 文件：
   `slides`（课件）、`instructional_design`（教学设计）、`lesson_plan`（表格式授课教案）、`transcript`（完整逐字稿）、`worksheet`（学生学习单）、`operations_manual`（设备与资源操作手册）、`unit_guide`（单元教学指南）。
3. **路径穿越防护闸门**：所有相对路径经 `.resolve(strict=True)` 后必须满足 `path.is_relative_to(root_dir)` 且后缀为 `.pdf`。
4. **可提取性与完整性闸门**：使用 PyMuPDF（`fitz`）逐页提取文本，任一 PDF 若可提取文本页数为 0 直接报错回滚；计算每份文件 `SHA-256` 哈希落档。
5. **待审定标记闸门**：导入结果强制附带 `"approved_for_training": false`，且 `is_private = 1`；在教研组完成抽检并配置经审定的私有题库前，学员端无法开启私有课正式考核。

### Manifest 模板示例（保存在私有目录，勿提交至开源仓库）

```json
{
  "curriculum_id": "private-org-course-u01-l01",
  "title": "Your Organization Private Course Pilot (Example Manifest)",
  "version": "v1.0.0-internal",
  "unit_title": "Unit 1: Foundations",
  "lesson_title": "Lesson 1: Core Concepts & Safety",
  "sources": {
    "slides": "unit01/lesson01/slides.pdf",
    "instructional_design": "unit01/lesson01/instructional_design.pdf",
    "lesson_plan": "unit01/lesson01/lesson_plan.pdf",
    "transcript": "unit01/lesson01/transcript.pdf",
    "worksheet": "unit01/lesson01/student_worksheet.pdf",
    "operations_manual": "unit01/lesson01/operations_manual.pdf",
    "unit_guide": "unit01/unit01_guide.pdf"
  }
}
```

---

## 五、分阶段工程演进施工路线图

| 阶段 | 目标与范围 | 关键复用组件（全兼容 MIT / Apache-2.0） | 阶段出口验收门禁 |
|---|---|---|---|
| **Phase 1（当前 · 已可运行）** | 通用开源核心、10 项 `SKILL.md`、Actor 绑定 CLI/MCP、7 类私有 PDF 导入、三端适配/降级包、离线评测与隐私审计 | Python 标准库 + SQLite FTS5 + `agentskills` + `mattpocock/skills`(MIT) + `mcp` SDK + PyMuPDF | `unittest` 全绿 + `eval` 8/8 + `audit-public` 0 违规 + 三端真机冒烟通过 |
| **Phase 2（内部生产化前后台）** | FastAPI 响应式前后台（选课分组/备课/磨课/隔离考场/人工审评台）、OAuth 2.1 Streamable HTTP MCP、混合向量检索、正式课堂双屏模式 | `PrefectHQ/fastmcp` (`Apache-2.0`) + `docling-project/docling` (`MIT`) + `asg017/sqlite-vec` (`MIT/Apache-2.0`) + `openai-agents-python` (`MIT`, 薄适配) | 多用户并发隔离测试 + `Inspect AI` 多轮模拟评测 + `Promptfoo` 防越狱红队 0 泄露 |
| **Phase 3（生态开源与学生端隔离）** | 公开 GitHub 仓库与 CI、跨学科 Skill 市场、贝叶斯掌握度追踪（BKT）、独立隔离的未成年人学生端 | `CAHLR/pyBKT` (`MIT`) + `Khan/perseus` (`MIT`) + `learning-commons-org/agent-skills` (`Apache-2.0`) | 真实培训前后测 L3 达标 + 未成年人隐私合规专项审计 + 社区复现验证 |
