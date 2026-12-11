# 02 · 完整系统蓝图（System Architecture Blueprint）

> 本文档定义 **AI Education Harness** 的顶层系统蓝图：分层架构、控制论状态机、信任与防作弊边界、公私知识库解耦契约，以及面向任意高标准教育培训行业的通用扩展蓝图。

---

## 一、端到端分层架构蓝图

```mermaid
flowchart TB
    subgraph L1["1. 多端交互入口层 (Untrusted Client Layer)"]
        C1["OpenAI Codex (CLI / App / IDE)"]
        C2["Tencent WorkBuddy / CodeBuddy"]
        C3["豆包工作 / 个人版手工降级包"]
        C4["Future Web UI / Classroom Dual-Screen (Phase 2)"]
    end

    subgraph L2["2. 可移植技能与适配层 (Portable Skills & Adapters)"]
        S1["10 项标准 SKILL.md (agentskills.io)"]
        A1["Codex Adapter (.agents/skills + AGENTS.md)"]
        A2["WorkBuddy Adapter (~/.workbuddy/skills + CODEBUDDY.md)"]
        A3["Doubao Adapter (Pure-MD Skills + Manual Prompt Pack)"]
    end

    subgraph L3["3. 服务端信任边界与协议控制面 (Trusted Control Plane)"]
        API["TraineeAPI (Actor 服务端绑定 / RESERVED 字段拦截 / request_id 幂等)"]
        MCP["MCP Server (FastMCP stdio / Phase 2 OAuth 2.1 Streamable HTTP)"]
        OP["Operator Trusted CLI (provision / import-pilot / human-review)"]
    end

    subgraph L4["4. 教育控制论核心引擎 (EducationHarnessEngine)"]
        E1["Goal Backward-Design & Learning Router (跳过已掌握)"]
        E2["3 轮证据跃迁引擎 (首答 -> 纠错 -> 迁移)"]
        E3["考核硬隔离与服务端判分 (禁检索 / 拒自报分)"]
        E4["PPT 五大红线差异审查 (review_ppt)"]
        E5["20/30/50 评课引擎 (排自评 + >15分异常告警)"]
        E6["人工签审与证书门禁 (AI 永不自动发证)"]
    end

    subgraph L5["5. 三库证据底座 (SQLite + FTS5 / Optional sqlite-vec)"]
        B1["课程知识库 (Curricula / Units / Lessons / Chunks / Demos / Items)"]
        B2["教学实践库 (Teachers / Goals / Attempts / Feedback / PPT / Artifacts / PeerReviews)"]
        B3["能力评价库 (MasteryStates / AssessmentSessions / HumanReviews / Certificates / AuditEvents)"]
    end

    subgraph L6["6. 公私隔离数据源与评测治理层"]
        PUB["开源脱敏合成样例 (examples/sanitized_sample_curriculum.json)"]
        PRIV["私有内部课程库 (物理存放在开源包目录之外，仅内部分发给学员)"]
        QA["自动化单测 + 离线 Eval 基准 + audit-public 边界扫描"]
    end

    C1 --> A1 --> S1
    C2 --> A2 --> S1
    C3 --> A3 --> S1
    C4 --> MCP
    S1 --> MCP --> API --> L4
    OP --> L4
    L4 --> L5
    PUB -. "CI / 开源演示导入" .-> B1
    PRIV -. "包外 7 类原件 Manifest + SHA-256 本地导入" .-> B1
    QA --> L4
    QA --> L5
```

---

## 二、核心控制论状态机蓝图（Mastery State Machine）

掌握状态不是标签，而是**带证据链和防跳步守卫的有限状态机**：

```mermaid
stateDiagram-v2
    [*] --> unverified : 学员认领课时初始化 5 维度

    unverified --> attempted : Round 1 实质性独立作答 (>=20字，无红线错)
    unverified --> needs_reinforcement : Round 1 触发科学/安全误区或证据不足

    attempted --> needs_reinforcement : 追问复核发现核心缺口
    attempted --> mastered : Round 2 显式纠错修订通过

    needs_reinforcement --> needs_reinforcement : 修订后仍有概念/安全违规
    needs_reinforcement --> mastered : Round 2 提交 correction_notes + 修正答案通过

    mastered --> transfer_verified : Round 3 新情境迁移验证通过 (独立于前轮答案)
    mastered --> needs_reinforcement : 迁移验证暴露底层误解

    transfer_verified --> [*] : Learning Router 自动跳过该维度
```

### 状态机硬性不变量
1. **禁止跳步**：不能跳过 Round 1/Round 2 直接声称 `attempt_round=3` 进入 `transfer_verified`；迁移验证必须基于已有的纠错修订记录，且提供**不同于前轮的新情境作答**。
2. **禁止自报覆盖**：任何客户端传入的 `claimed_self_mastery`、`client_reported_score` 均被服务端拒绝或忽略，并记入审计事件。
3. **幂等与防篡改**：相同 `request_id` 重复提交完全一致的内容返回幂等结果；同一 `request_id` 若篡改作答内容直接报错拒收。

---

## 三、四模式隔离与零信任安全边界蓝图

```mermaid
flowchart LR
    subgraph M1["learning (学习陪学)"]
        L_A["允许: get_curriculum / get_lesson / search_knowledge / get_demo / get_next_task / submit_attempt"]
    end
    subgraph M2["rehearsal (磨课与安全演练)"]
        R_A["允许: edu-student-simulator / review_ppt / edu-practice-safety / submit_artifact"]
    end
    subgraph M3["assessment (正式专项考核 · 服务端锁定)"]
        A_A["仅允许: submit_assessment"]
        A_B["服务端硬阻断: search_knowledge / get_lesson / get_demo / get_next_task / submit_attempt"]
        A_C["私有未审定题库: 默认禁止开考，须教研审定后启用"]
    end
    subgraph M4["classroom_live (Phase 2 正式授课双屏)"]
        C_A["教师提词/设备手册/计时器 与 学生投屏严格隔离"]
    end

    M1 -->|"准备就绪"| M2
    M2 -->|"start_assessment"| M3
    M3 -->|"submit_assessment + 教研人工签审"| M4
```

### 双角色权责隔离
- **Trainee（不可信客户端，经 `TraineeAPI` / MCP 访问）**：
  - 身份 `actor`、认领课时 `lesson_id` 与模式 `mode` 由服务端在启动进程/鉴权令牌时绑定；客户端在参数里传入 `teacher_id`、`lesson_id`、`reviewer_name`、`client_reported_score`、`mode` 均立即触发 `HarnessSecurityError`。
  - 无法调用 `record_human_review` 或伪造 `external_promotion` 授权范围。
- **Operator / Teaching Research Reviewer（可信本地管理端 / 后续 RBAC 后台）**：
  - 负责 `import-pilot`（私有课程入库）、`provision`（为学员建档并绑定课时）、`human-review`（具名人工审核设备安全、完整录像与授课准入签审）。

---

## 四、公私彻底解耦契约（Open Source vs. Private Knowledge Base）

| 层面 | 开源通用仓库（`education_harness/`，公开发布） | 内部培训私有包（仅发给内部参训学员，永不开源） |
|---|---|---|
| **内容构成** | 控制面协议、状态机引擎、10 项通用 `SKILL.md`、三端适配器、评测/审计工具、合成脱敏样例 | 机构自研课件（PPTX/PDF）、教学设计、授课教案、逐字稿、学生学单、设备操作手册、单元指南、示范课录像、真实学员作业与评分 |
| **物理存储位置** | 独立可公开 Git 目录 `education_harness/` | **必须存放在 `education_harness/` 目录之外**（如 `~/.local/share/edu-harness-private/` 或机构加密网盘）；`__main__.py` 在代码中硬性校验 `import-pilot` 目标库路径不得位于开源包内 |
| **导入方式** | CI 自动加载 `examples/sanitized_sample_curriculum.json` | 教务管理员用 `import-pilot <manifest.json> <private_course_dir>` 导入本地私有 SQLite |
| **授权与发布审核** | 发布前必须通过 `audit-public` 0 违规扫描 + 仓库所有者最终确认 | 严禁上传公网仓库；群内提交物默认 `internal_training_only`，外宣/商用须另行书面授权 |

---

## 五、跨行业通用扩展蓝图

虽然首个真实落地场景是小学 AI 与具身智能教师岗前培训，但本蓝图中的全部原语天然适配以下高严谨度教育培训领域：

1. **高校实验课 / 工程实训（MIT HTMAA / 实验室安全准入）**：将“设备安全规则”映射为激光切割/3D 打印/危化品操作规范，人工审核门禁映射为助教现场实操签字。
2. **医疗 / 护理临床规培**：将“科学误区红线”映射为临床禁忌症红线，“迁移验证”映射为变异病例问诊，人工门禁映射为主治医师床旁考核。
3. **企业新员工岗位认证 / 售前与讲师认证**：将 20/30/50 评课权重与三项同行评议法直接复用于内部认证试讲，彻底消除“只看 PPT 讲稿、不验真实应对能力”的培训水分。
