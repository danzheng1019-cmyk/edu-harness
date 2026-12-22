---
name: edu-delivery-pack
description: 把一课组装成离线交付包：互动页、教师手册、精讲与抽背音频脚本、按句 TTS 清单、纯白打印过关卷和独立答案页。默认不联网合成音频。
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Delivery Pack"
---

# 多模态交付包（Delivery Pack）

## 何时使用
教师需要一课可带走的材料：上课互动页、自己看的手册、可听的讲稿、可打印的过关卷。

## 不做什么
- 默认不调用任何 TTS 或外网服务。`--tts edge` 在本版本仍只写清单。
- 不把密钥写进导出文件。
- 不把学生卷和答案页做成同一个文件。
- 不把生成包提交回本仓库。

## 许可边界
吸收的是「精讲对谈 + 留白抽背 + 纯白打印页」的交付结构。禁止复制第三方商品页文案、音频或教材教参原文。古诗文原文须由教师按所用课本版本核对。

## 做法
1. 准备课时规格和交付规格：精讲对谈、抽背问答、每日一练、过关题与答案。
2. 运行：
   ```bash
   PYTHONPATH=src python3 -m education_harness.cli build-delivery-pack path/to/delivery.json -o /tmp/delivery-pack/ --tts manifest
   ```
3. 投屏用互动页默认视图。打印选 A4、纯白背景。单句改词后只重跑清单里对应的那一句 id。
