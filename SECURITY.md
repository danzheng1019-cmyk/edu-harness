# Security & Academic Integrity Policy

AI Education Harness is designed for high-stakes educational training where **academic integrity, hardware safety, privacy, and human certification authority** are security boundaries — not optional UX niceties.

## Threat Model & Enforced Boundaries

| Boundary | Threat Mitigated | Enforcement Layer |
|---|---|---|
| **Actor & Scope Binding** | Trainee spoofing another learner's `teacher_id`, switching lessons, or calling reviewer tools | `TraineeAPI` (`api.py`) blocks `RESERVED` fields and binds `actor` + `lesson_id` server-side |
| **Formal Assessment Lock** | Prompt injection or tool abuse to look up curriculum answers/hints mid-exam | Active `in_progress` assessment locks all tools except `submit_assessment` |
| **Anti-Cheat Scoring** | Client self-reporting scores or mastery elevation | `client_reported_score` & `claimed_self_mastery` rejected/ignored server-side |
| **Human-in-the-Loop Gate** | AI agent auto-granting teaching qualifications or hardware safety clearance | `record_human_review` rejects AI/bot actors; `get_certificate` requires named human approvals and immediately revokes eligibility if any scope is rejected |
| **Private Curriculum Isolation** | Accidental open-source leakage or path traversal during PDF import | `__main__.py` forbids private DBs inside the package; `pilot.py` enforces `is_relative_to(root)` + SHA-256; `audit.py` blocks secrets, local paths, and private markers |

## Responsible Disclosure

- Never open a public issue containing real credentials, private student/teacher PII, or proprietary curriculum files.
- Report suspected security, privacy, or assessment-bypass vulnerabilities privately to the repository maintainers with a minimal synthetic reproduction case (using `examples/sanitized_sample_curriculum.json`).
