---
name: edu-class-workbench
description: 把虚构或教师自备的班级成绩规格渲染成离线单文件工作台，完成录入、进退步分析、期末评语草稿和 16:9 大屏。不联网，不写入掌握度状态机。
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Class Workbench"
---

# 班级成绩工作台（Class Workbench）

## 何时使用
班主任或任课教师要在家长会前看进退步、写期末评语、准备班级大屏，并且电脑可能断网。

## 不做什么
- 不把成绩写入掌握度状态机，也不替代正式考核。
- 不内置联网模型调用。评语只给可复制提示词和可编辑草稿。
- 不把真实学生姓名、成绩或评语提交回本仓库。生成文件留在包外路径。
- 评语正文不写排名和分数。

## 许可边界
可以学习公开产品的工作台结构：侧栏、主区、本地备份、进退步规则、大屏放映。禁止复制班主任工作台（教师班主任工作台非商业许可协议第 1.0 版）的源码、图标、插画、配色原值、示例班级或页面文案。本仓库实现与样例全部原创，样例姓名全部虚构。

## 做法
1. 准备 JSON：班级、虚构或已授权的学生、三次考试、阈值、大屏页。
2. 运行：
   ```bash
   PYTHONPATH=src python3 -m education_harness.cli render-class-workbench path/to/workbench.json -o /tmp/workbench.html
   ```
3. 缺考不计入平均。退步或进步默认按名次变化 5 名；连续两次退步且累计达到阈值才进入关注名单。
4. 换电脑前导出备份。需要隐去姓名时加 `--anonymize`。
