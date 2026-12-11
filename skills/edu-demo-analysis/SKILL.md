---
name: edu-demo-analysis
description: Analyze master instructor Demo lessons and structure peer lesson critiques using the mandatory three-part observation rubric (strengths, gaps, and actionable redesign if teaching personally).
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Demo Analysis"
---

# Demo Analysis & Three-Part Peer Critique

## Workflow
1. Retrieve indexed Demo segments via `get_demo` (or inspect provided transcript/timestamps). If timestamps are unavailable, note that clearly.
2. Prompt the trainee to observe first and produce their own critique before showing model commentary.
3. Require all **three mandatory peer critique sections** (no generic praise):
   - **值得学习的地方（Strengths）**: Must anchor to a specific teaching step, question, or student evidence moment.
   - **欠缺的点（Gaps）**: Must identify a concrete scientific, pacing, interaction, or safety shortcoming.
   - **如果是我讲，我会怎么改（My Concrete Redesign）**: Must supply replacement teacher phrasing, activity step, or verification question.
4. Record structured observations so they link into the trainee's archive (`第X组_姓名_第XX课`).
