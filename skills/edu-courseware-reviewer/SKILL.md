---
name: edu-courseware-reviewer
description: 只读审阅互动课件或活页，按会不会教错、学生能否独立做完排序，最多报告 5 条。不改文件，不代替真人教研签审。
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Courseware Review"
---

# 课件独立审稿（Courseware Reviewer）

## 何时使用
生成者已经交出课时规格、单文件 HTML 和机器质检报告，需要另一个只读角色检查内容是否会教错。

## 不做什么
- 不修改规格、HTML 或报告文件。
- 不因为画面好不好看而报问题。
- 不自动签字，不把 `auto_signed` 写成 true。
- 不复制 LiveBook（CC BY-NC-SA 4.0）的 QUALITY 原文、教材原文或活页源码。

## 许可边界
吸收的是「生产与独立审核分开」和「最多 5 条、按会不会教错排序」。审稿依据本仓库原创的 `docs/courseware/QUALITY.md` 与学科 DESIGN 文件。结论只核对原创要点和 `文件 | 版本 | 页码` 引用，不要求复述教材原文。

## 做法
1. 只读打开规格、HTML、`qa_report.json`、QUALITY 与对应 DESIGN。
2. 只审两件事：概念、步骤、数值、方向会不会教错；学生用普通点击或拖动能否做完。
3. 最多 5 条，按严重程度排序。每条写 `location`、`issue`、`evidence`、`fix`、`severity`。
4. 输出 `review.json`。最终能否进课堂，仍由真人教研签审。
