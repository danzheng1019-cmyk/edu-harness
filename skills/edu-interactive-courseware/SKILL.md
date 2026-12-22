---
name: edu-interactive-courseware
description: 把教师自拟的课时规格渲染成点开即用的单文件 HTML 互动课件，并同步教案、逐字稿与错因下一练。适用于连线、拖拽分类、排序、填空、分步讲解和儿童语言启蒙绘本页。不替代掌握度状态机，不写入正式考核。
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Interactive Courseware"
---

# 单文件互动课件（Interactive Courseware）

## 何时使用
教师已经有自己的目标、活动和原件引用，需要一份**双击就能上课**的练习页：连线、拖入类别、排序、填空，外加可逐步揭示的讲解，或一小组原创绘本页（中文讲述 + 目标语短句）。同时要交出教师逐字稿和分钟教案，并过现有六件套审计。

## 不做什么
- 不把练习结果写进掌握度状态机。正式掌握度仍走 `submit_attempt`，正式考核仍走服务端隔离。
- 不把标准答案放进学生默认视图。答案、逐字稿和分钟教案只在教师模式里出现。默认投屏不显示教师按钮。
- 不生成需要服务器、账号或外网字体的课件。
- 不把机构私有课件、第三方培训素材、真实学员作答提交回本仓库。生成文件留在包外路径。

## 许可边界
可以按公开产品能力自己设计练习，禁止把下列内容抄进规格、HTML 或技能正文：AutoPPT 示例课件（教学内容为 CC BY-NC-SA 4.0）、无 LICENSE 文件的互动课件实现、MathLens（CC BY-NC 4.0）、banana-slides 与 FreeLingo（AGPL-3.0）、Education Agent Skills（CC BY-SA 4.0）、班主任工作台（非商业许可）、LiveBook（CC BY-NC-SA 4.0）。样例故事必须是新写的。活页结论只写原创要点，并附来源引用。

## 做法
1. 用简体中文写课时规格 JSON：学段、领域包、`文件 | 版本 | 页码` 引用、目标、分钟活动、逐页讲稿、互动、学习单和离线/安全说明。
2. 低段和学前把提示与绘本页写成短句。科学课至少保留一个「观察还是猜测」互动，以及三步以上的分步讲解。语言启蒙页同时给出目标语短句。
3. 运行：
   ```bash
   PYTHONPATH=src python3 -m education_harness.cli render-interactive path/to/lesson.json -o /tmp/lesson.html
   ```
4. 审计未通过时不要把 HTML 发给课堂。学生页核对后只给出下一练提示；全对才进入迁移句。
5. 课堂投屏用默认视图。教师提词另开同一文件并加上 `?teacher=1`，或按 Ctrl+Shift+T / Alt+Shift+T，或使用工作台原有双屏。
6. 活页规格把 `profile` 设为 `live-sheet`，顺序是预测、动手、记录、结论要点。渲染后运行 `qa-courseware`，再交给只读审稿技能。
