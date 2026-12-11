# AI Education Harness — 通用教育培训开源文档总览（Master Index）

> **公私边界铁律（必读）**
> 本仓库（`education_harness/`）是**100% 通用的开源教育培训 Harness 工程**，仅包含与具体学科/商业课程解耦的控制面协议、状态机引擎、可移植 `SKILL.md` 技能包、跨平台适配器、评测基准、安全审计脚本与人工合成脱敏样例。
> **任何机构的私有课件、教案、逐字稿、第三方培训素材、真实学员对话与录像均严禁进入本开源仓库**；内部培训机构的私有课程知识库仅在内部发放给参训学员，并通过本工程提供的“包外隔离本地导入接口”在本地加载使用。

---

## 文档地图（按“是什么 → 为什么 → 怎么做 → 施工图 → 使用说明 → 评测治理”）

| 序号 | 文档 | 回答的核心问题 | 适用读者 |
|---|---|---|---|
| **01** | [01_WHAT_AND_WHY.md](01_WHAT_AND_WHY.md) | **是什么 & 为什么**：第一性原理、教育控制论闭环、以及“常青藤 / MIT 标准 100x”的可证伪工程化标尺 | 所有人（先读） |
| **02** | [02_BLUEPRINT.md](02_BLUEPRINT.md) | **完整系统蓝图**：整体分层架构、掌握度状态机、四模式信任边界、公私解耦契约、跨行业通用模型 | 架构师、教研负责人、技术评审 |
| **03** | [03_CONSTRUCTION_DRAWINGS.md](03_CONSTRUCTION_DRAWINGS.md) | **工程施工图**：模块依赖、三库 SQLite ER 图、Actor 绑定 MCP/CLI 线级契约、7 类原件导入施工规范、分期演进 | 研发工程师、开源贡献者 |
| **04** | [04_USER_AND_OPERATOR_MANUAL.md](04_USER_AND_OPERATOR_MANUAL.md) | **全角色使用说明**：5 分钟跑通、管理员私有库导入与人工签审 SOP、学员三端（Codex / WorkBuddy / 豆包）实战与降级手册 | 培训管理员、教研员、参训学员 |
| **05** | [05_EVALUATION_AND_GOVERNANCE.md](05_EVALUATION_AND_GOVERNANCE.md) | **评测实验、防作弊红队与开源治理**：四层验证金字塔、对照实验设计、SBOM 许可红线与发布前隐私审计 | QA、评测研究者、社区维护者 |
| **06** | [06_DEMO_AND_CLASSROOM_GUIDE.md](06_DEMO_AND_CLASSROOM_GUIDE.md) | **功能实拍演示与课堂 / Codex 使用指南**：6 张真实 Web/课堂双屏截图演示、Codex 备课 SOP 与课堂双屏授课流程 | 教师、参训学员、现场助教 |
| **07** | [07_ECOSYSTEM_AND_INTEGRATION.md](07_ECOSYSTEM_AND_INTEGRATION.md) | **生态对接与不重复造轮子指南**：对接 `haolpku/Omni-Edu`（Apache-2.0）、`GeminiLight/gen-mentor`（CC0-1.0）等同类开源项目 | 架构师、算法与教育研究者 |

---

## 核心工程目录速查

```text
education_harness/
├── README.md                  # 开源仓库首页与快速开始
├── LICENSE / NOTICE           # Apache-2.0 许可与第三方开源归属声明（含 Matt Pocock MIT 致谢）
├── pyproject.toml             # 零核心强依赖打包配置 + 可选扩展（mcp / ingest / rag / agents / evals）
├── docs/                      # 本目录：完整蓝图、施工图、使用说明与评测治理文档
├── schemas/                   # 版本化控制面协议（protocol-v1.json）与可配置评分量规
├── src/education_harness/     # 核心引擎、三库存储、Actor 绑定 Facade、MCP/CLI、7 类原件导入、评测与审计
├── skills/                    # 10 项符合 agentskills.io 标准的纯 Markdown 可移植 SKILL.md 技能包
├── adapters/                  # Codex / WorkBuddy / 豆包工作 三端适配模板、安装脚本与零阻塞降级包
├── examples/                  # 100% 合成公开脱敏样例（供 CI 与首次体验，零私有 IP）
├── evals/                     # 可复现离线评测用例集（对齐质量门槛 QG-1～QG-9）
└── tests/                     # 单元测试、Pilot 全流程安全流测试、官方 MCP SDK 传输集成测试
```
