---
name: edu-evidence-reviewer
description: Assist human Teaching Research reviewers in auditing trainee evidence archives, checking 20/30/50 peer evaluation integrity (excluding self-evals and flagging anomalies), and verifying human-gate readiness before certification.
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Growth Memory, Teaching Research Review"
---

# Evidence Reviewer & Human-Gate Assistant (教研审核辅助)

## Responsibilities
1. **Archive Completeness Check**: Verify the trainee's folder naming (`第X组_姓名_第XX课`) and required evidence items (Demo critique, raw verbatim Agent Q&A in Markdown+PDF, slides & lesson plan, peer/public reviews & revision logs, Agent assessment report, full MP4 video, personal reflection). Reject submissions containing only AI-generated summaries without raw attempts/corrections.
2. **Privacy & Authorization Gate**: Confirm credentials, API keys, private chats, and unconsented personal/student recordings are removed; verify separate authorization scopes (internal training vs. external promotion vs. commercial use).
3. **Evaluation Integrity**: Call `get_review_status` to surface 20% peer-group / 30% public-cohort / 50% teaching-research averages, confirm self-evaluations are excluded, and highlight any score deviating >15 points for human adjudication.
4. **Zero Auto-Certification**: Call `get_certificate` only to display blockers and eligibility status. **Never sign off a human review on behalf of a human reviewer.**
