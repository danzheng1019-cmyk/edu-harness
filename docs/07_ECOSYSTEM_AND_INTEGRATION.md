# 07 · 开源生态对接与“不重复造轮子”分层拼接指南（OmniEdu & 同类项目融合）

> **工程原则：补强化而非替换，只做控制论控制面与教学闭环，绝不重复造底层模型、文档解析器或学术评测基准的轮子。**

---

## 一、为什么 **问学 · EduHarness** 与 `haolpku/Omni-Edu` 等项目是天然互补而非竞争？

```mermaid
flowchart TB
    L1["交互与多端层: Codex / WorkBuddy / 豆包工作 / Web 极简双屏"]
    L2["问学 · EduHarness 控制面 (本仓库): Actor 绑定 MCP / 3 轮证据状态机 / 考核防作弊锁 / PPT 五大红线 / 6 件套资料审校 / 人工签审门禁 / 6 大领域包"]
    L3["可插拔教育基座模型层 (不自训模型): haolpku/Omni-Edu (4B/9B/27B Apache-2.0) / 任意 OpenAI 兼容端点 / Ollama / 本地 vLLM"]
    L4["先修技能图谱与自适应路由: 借鉴 GeminiLight/gen-mentor (CC0-1.0) & oppia/oppia (Apache-2.0)"]
    L5["外部文档解析与评测基准 (不重造基准): Docling (MIT) / sqlite-vec / OmniEdu 12 项教育基准 (K12-Bench, MathTutorBench, LongTutor) / Inspect AI (MIT) / Promptfoo (MIT)"]

    L1 --> L2
    L2 --> L3
    L2 --> L4
    L2 --> L5
```

---

## 二、已核验同类开源教育项目对比与融合裁决（2026-12-11 实时核验）

| 仓库 | 研发背景 | 核验 SPDX 许可 | 核心强项（绝不重造） | 与问学 · EduHarness 的互补裁决 |
|---|---|---|---|---|
| **[`haolpku/Omni-Edu`](https://github.com/haolpku/Omni-Edu)** | 北京大学 + 国科大 + 中关村学院 | **`Apache-2.0`**（代码与 SDK；权重依各自模型许可） | K12 专精开源多模态基座（4B/9B/27B，文本+手写/几何图片）、“从解题到辅导”四大支柱、19 类教学任务指令（`solve_reasoned` / `diagnose_and_correct` / `knowledge_point` / `multiturn_socratic` / `multihint`）、12 项教育基准（`K12-Bench` / `MathTutorBench` / `EDUMATH` / `LongTutor`）与 `omniedu judge/report` CLI | **直接对接复用（Adopt Plug-in）**：作为 `providers.py` 首选开源教育模型后端与外部基准桥接层；本仓库已对齐其四大支柱任务分类并新增 `eval-report` Markdown 报告 |
| **[`GeminiLight/gen-mentor`](https://github.com/GeminiLight/gen-mentor)** | WWW 2025 Oral | **`CC0-1.0`** | 目标导向多智能体框架（Goal Refiner / Skill Mapper / Adaptive Learner Profiler / Learning Path Scheduler），打破刚性 MOOC 与散乱聊天 | **借鉴并落地模式（Adopt Pattern）**：在 `router.py` 实现先修技能图谱 DAG 调度、已掌握跳过与先修解锁前置校验 |
| **[`Open-TutorAi/open-tutor-ai-CE`](https://github.com/Open-TutorAi/open-tutor-ai-CE)** | 开源社区版 | **`BSD-3-Clause`** | 模块化本地 Ollama/OpenAI 兼容多模型接入与本地教材 RAG | **参考借鉴（Reference）**：保持本仓库 `providers.py` 对本地 Ollama / vLLM 的零依赖兼容 |
| **[`THU-MAIC/OpenMAIC`](https://github.com/THU-MAIC/OpenMAIC)** | 清华大学 | **`MIT`** | 多智能体交互课堂（AI 师 + AI 同学）、白板与分域评测 | **参考借鉴（Reference）**：多角色课堂磨课模拟与分域评测结构 |
| **[`HKUDS/DeepTutor`](https://github.com/HKUDS/DeepTutor)** | 香港大学 | **`Apache-2.0`** | 双循环解题/出题与多层学习记忆、`TutorBench` | **参考借鉴（Reference）**：多层长期学习记忆与错因诊断 |
| **[`bigdata-ustc/Agent4Edu`](https://github.com/bigdata-ustc/Agent4Edu)** | 中国科大（AAAI 2025） | **未声明明确开源许可（默认保留版权）** | LLM 学生代理模拟学习者作答数据与认知记忆 | **仅参考学术论文理念，严禁拷贝源码（Exclude Code）** |

---

## 三、如何把 `OmniEdu`（4B / 9B / 27B）直接插进 **问学 · EduHarness**

### 1. 本地或内网启动 OmniEdu OpenAI 兼容推理服务（例如 vLLM / Ollama）
参照 [`haolpku/Omni-Edu`](https://github.com/haolpku/Omni-Edu) 官方文档启动 OpenAI 兼容端口（例如 `http://127.0.0.1:8000/v1`）。

### 2. 通过 `providers.py` 直接按教学任务类型调用（自动受考核锁保护）
```python
from education_harness.providers import OpenAICompatibleEduProvider, ProviderConfig

provider = OpenAICompatibleEduProvider(
    ProviderConfig(
        provider_name="omniedu-local",
        base_url="http://127.0.0.1:8000/v1",
        model="OmniEdu-9B",
    )
)

# 支持多模态图片（如学生手写作业/实验观察单）+ 课程原件引用约束
payload = provider.build_payload(
    user_text="请诊断这位学生对‘电风扇是否是具身智能’的作答漏洞，不要直接给标准答案。",
    task="diagnose_and_correct",
    image_urls=["https://example.local/student_worksheet.png"],
    context_citations=["sample_L01_slides.txt | sample-1.0.0 | P2"],
    assessment_locked=False,
)
```
> **安全联动**：当正式考核激活（`assessment_locked=True`）时，调用 `multihint` 或 `solve_reasoned` 将被客户端适配层直接抛出 `PermissionError` 拦截，绝不泄露提示或标准答案。

### 3. 联合评测（本仓库控制面门禁 + OmniEdu 12 项教育基准）
- 运行本仓库控制面与红线评测并导出 Markdown 报告：
  ```bash
  PYTHONPATH=src python3 -m education_harness.cli eval-report
  ```
- 运行底层模型学科/辅导基准（直接复用上游，不重造）：
  ```bash
  pip install "omniedu[eval]"
  omniedu eval --list   # K12-Bench, MathTutorBench, EDUMATH, LongTutor 等
  ```

---

## 四、v0.5 课堂互动与启蒙内容：只吸收能力，不并入受限材料（2026-12-17）

v0.5 在 `interactive.py` 自行实现单文件 HTML 课件，并把它交回 `courseware-authoring` 的六件套审计。练习结果只产生「下一练」，不调用 `submit_attempt`，也不打开正式考核。领域包侧的衔接写在 `k12-subjects`、`science-pbl`、`multilingual` 与 `courseware-authoring` 的技能说明里。

| 公开项目 | 核验许可 | 吸收的能力 | 本仓库的做法 |
|---|---|---|---|
| [THU-MAIC/OpenMAIC](https://github.com/THU-MAIC/OpenMAIC) | MIT | 课堂里可操作的互动，以及一块逐步展开的讲解板 | 单文件内的连线、分类、排序、填空和分步讲解 |
| [HKUDS/DeepTutor](https://github.com/HKUDS/DeepTutor) | Apache-2.0 | 按未掌握点安排下一次练习 | `recommend_practice_path`：只返回第一道未掌握题的错因提示 |
| [andrewalumkal/VisualLearning.Skill](https://github.com/andrewalumkal/VisualLearning.Skill) | MIT | 一步一步揭示的可视化讲解 | 教师自拟的 `visual_steps`，一次只显示当前步 |
| [HarleyCoops/Math-To-Manim](https://github.com/HarleyCoops/Math-To-Manim) | MIT | 把过程拆成可看的顺序 | 不引入 Manim / Blender，只用课堂里能点开的步骤 |
| [cn-vhql/StoryCraft](https://github.com/cn-vhql/StoryCraft) | MIT | 分页绘本加教师领读 | 规格里的 `story_pages`；样例故事为新写的《小纸船与风》 |
| [pretzelai/openlingo](https://github.com/pretzelai/openlingo) | 见上游仓库 | 语言练习中的配对与填空 | 同一套连线、填空组件服务语言启蒙短句；不导入词典 |
| [xingjunm/autoppt](https://github.com/xingjunm/autoppt) | 代码 MIT；示例课件教学内容 CC BY-NC-SA 4.0 | 一份 HTML 同时带上教师讲稿 | 教师面板放逐字稿和分钟教案；**不复制第 1 周示例内容** |

明确没有并入的材料：

- `tanghua-git/html-interactive-courseware`：GitHub 未识别协议，仓库没有 LICENSE 文件。只保留「连线、拖拽、排序、填空、单文件、点开即用」这一产品描述，代码是自己写的。
- MathLens（CC BY-NC 4.0）、banana-slides 与 FreeLingo（AGPL-3.0）、Education Agent Skills（CC BY-SA 4.0）：不复制正文、代码或媒体。
- 公开帖子里的销量、流水没有核验，不写入仓库。

渲染公开样例：

```bash
PYTHONPATH=src python3 -m education_harness.cli render-interactive examples/interactive_paper_boat.json -o /tmp/paper-boat.html

---

## 五、v0.6 工作台、活页质检与交付包：只吸收结构，不并入受限材料（2026-12-22）

v0.6 继续只吸收交互结构和质检流程。班主任工作台按其非商业许可排除源码与素材；LiveBook 按 CC BY-NC-SA 4.0 排除源码、插画和教材原文。本仓库的工作台、活页、质检和交付包均为原创实现。样例学生姓名全部虚构。

| 公开来源 | 许可 | 吸收的能力 | 本仓库的做法 |
|---|---|---|---|
| 班主任工作台公开产品说明 | 非商业许可 | 单文件教务工作台、本地备份、进退步、大屏放映 | `render-class-workbench`，原创界面与虚构样例 |
| LiveBook 公开产品说明 | CC BY-NC-SA 4.0 | 预测—实验—结论、机器质检加独立审稿 | 活页组件、`qa-courseware`、只读审稿技能 |
| 音频伴学与交付包公开说明 | 帖子描述，无并入源码 | 精讲对谈、留白抽背、纯白打印页 | `build-delivery-pack`，默认只写 TTS 清单 |
```
